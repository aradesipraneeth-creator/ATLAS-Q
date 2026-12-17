import os, json, math, re, datetime
from typing import Optional
import torch
import torch.nn as nn
import torch.nn.functional as F
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
META_PATH = os.path.join(BASE_DIR, "outputs/lnn_gnn/graph_meta.json")
LNN_PATH = os.path.join(BASE_DIR, "outputs/final_model/cfc_lnn_final.pt")
GNN_PATH = os.path.join(BASE_DIR, "outputs/final_model/gatv2_ap_final.pt")

DEFAULT_DISTRICTS = [
    ["Srikakulam", 18.30, 83.90, 12.0],
    ["Vizianagaram", 18.11, 83.40, 74.0],
    ["Visakhapatnam", 17.69, 83.22, 5.0],
    ["Anakapalli", 17.69, 83.00, 28.0],
    ["Alluri Sitarama Raju", 17.83, 82.60, 650.0],
    ["Kakinada", 16.99, 82.25, 2.0],
    ["East Godavari", 17.00, 81.78, 18.0],
    ["Dr. B.R. Ambedkar Konaseema", 16.58, 81.98, 2.0],
    ["West Godavari", 16.54, 81.52, 5.0],
    ["Eluru", 16.71, 81.10, 22.0],
    ["Krishna", 16.18, 81.13, 3.0],
    ["NTR", 16.51, 80.65, 23.0],
    ["Guntur", 16.31, 80.44, 31.0],
    ["Bapatla", 15.90, 80.47, 4.0],
    ["Palnadu", 16.20, 79.80, 110.0],
    ["SPSR Nellore", 14.44, 79.99, 18.0],
]
DEFAULT_RIVER_EDGES = [[6, 5], [6, 7], [8, 10], [12, 13], [11, 10]]

if os.path.exists(META_PATH):
    with open(META_PATH, "r", encoding="utf-8") as f:
        _meta = json.load(f)
    DISTRICTS = _meta.get("districts", DEFAULT_DISTRICTS)
    RIVER_EDGES = _meta.get("river_edges", DEFAULT_RIVER_EDGES)
else:
    DISTRICTS = DEFAULT_DISTRICTS
    RIVER_EDGES = DEFAULT_RIVER_EDGES

N_DIST = len(DISTRICTS)

def _build_district_lookup(districts):
    lookup = {}
    for d in districts:
        full_name = d[0]
        lookup[full_name.lower()] = d
        short = full_name.lower().replace("spsr ", "").replace("sri potti sriramulu ", "").replace("dr. b.r. ambedkar ", "")
        lookup[short] = d
    lookup["nellore"] = districts[-1]
    lookup["konaseema"] = next((x for x in districts if "konaseema" in x[0].lower()), districts[0])
    lookup["vizag"] = next((x for x in districts if "visakhapatnam" in x[0].lower()), districts[0])
    return lookup

DISTRICT_LOOKUP = _build_district_lookup(DISTRICTS)

def resolve_district(text: str):
    low = text.lower()
    for key in sorted(DISTRICT_LOOKUP.keys(), key=len, reverse=True):
        if re.search(r"\b" + re.escape(key) + r"\b", low) or key in low:
            return DISTRICT_LOOKUP[key]
    return DISTRICT_LOOKUP.get("kakinada", DISTRICTS[0])

def imd_category(knots: float) -> str:
    if knots >= 120: return "Super Cyclonic Storm (SuCS)"
    if knots >= 90:  return "Extremely Severe Cyclonic Storm (ESCS)"
    if knots >= 64:  return "Very Severe Cyclonic Storm (VSCS)"
    if knots >= 48:  return "Severe Cyclonic Storm (SCS)"
    if knots >= 34:  return "Cyclonic Storm (CS)"
    if knots >= 28:  return "Deep Depression (DD)"
    if knots >= 17:  return "Depression (D)"
    return "Low Pressure Area / No Active Cyclonic Disturbance (< 17 kt)"

class CfCLiquidNet(nn.Module):
    def __init__(self, input_dim=4, hidden_dim=64, output_dim=2):
        super().__init__()
        self.hidden_dim = hidden_dim
        self.W_g = nn.Linear(input_dim + hidden_dim, hidden_dim)
        self.W_b = nn.Linear(input_dim + hidden_dim, hidden_dim)
        self.tau_base = nn.Parameter(torch.linspace(0.5, 4.0, hidden_dim))
        self.drop = nn.Dropout(0.1)
        self.head = nn.Linear(hidden_dim, output_dim)

    def forward(self, x, dt, h=None):
        if h is None:
            h = torch.zeros(x.size(0), self.hidden_dim, device=x.device)
        inp = torch.cat([x, h], dim=-1)
        gate = torch.sigmoid(self.W_g(inp))
        tau_eff = F.softplus(self.tau_base) / (1.0 + 1.5 * gate)
        decay = torch.exp(-dt / tau_eff)
        candidate = torch.tanh(self.W_b(inp))
        h_next = self.drop(h * decay + candidate * (1.0 - decay))
        return self.head(h_next), h_next, tau_eff

def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))

adj = torch.zeros((N_DIST, N_DIST))
river_mask = torch.zeros((N_DIST, N_DIST))
for i in range(N_DIST):
    for j in range(N_DIST):
        if i == j:
            adj[i, j] = 1.0
        else:
            d = haversine_km(DISTRICTS[i][1], DISTRICTS[i][2], DISTRICTS[j][1], DISTRICTS[j][2])
            if d <= 145.0:
                adj[i, j] = 1.0 / (1.0 + d / 50.0)
for src, dst in RIVER_EDGES:
    if src < N_DIST and dst < N_DIST:
        adj[dst, src] = max(adj[dst, src].item(), 1.0)
        river_mask[dst, src] = 0.45

elev_norm = torch.tensor([1.0 / (1.0 + max(0.0, d[3]) / 10.0) for d in DISTRICTS])

class DynamicGATv2Layer(nn.Module):
    def __init__(self, in_dim, out_dim):
        super().__init__()
        self.W = nn.Linear(in_dim * 2, out_dim, bias=False)
        self.a = nn.Linear(out_dim, 1, bias=False)

    def forward(self, h, adj_mat, r_mask):
        N = h.size(0)
        hi = h.unsqueeze(1).repeat(1, N, 1)
        hj = h.unsqueeze(0).repeat(N, 1, 1)
        e = self.a(F.leaky_relu(self.W(torch.cat([hi, hj], dim=-1)), 0.2)).squeeze(-1) + r_mask
        e = e.masked_fill(adj_mat == 0, -1e9)
        alpha = F.softmax(e, dim=-1)
        return 0.65 * h + 0.35 * torch.matmul(alpha, h), alpha

class APHazardGATv2(nn.Module):
    def __init__(self, in_dim=3, hidden_dim=16):
        super().__init__()
        self.enc = nn.Linear(in_dim, hidden_dim)
        self.gat1 = DynamicGATv2Layer(hidden_dim, hidden_dim)
        self.gat2 = DynamicGATv2Layer(hidden_dim, hidden_dim)
        self.head = nn.Linear(hidden_dim, 1)

    def forward(self, x, adj_mat, r_mask):
        h = F.relu(self.enc(x))
        h, _ = self.gat1(h, adj_mat, r_mask)
        h, a2 = self.gat2(h, adj_mat, r_mask)
        return torch.sigmoid(self.head(h)).squeeze(-1) * 100.0, a2

lnn_model = None
gat_model = None
MODEL_MODE = "physics_fallback"

try:
    if os.path.exists(LNN_PATH) and os.path.exists(GNN_PATH):
        _lnn = CfCLiquidNet()
        _lnn.load_state_dict(torch.load(LNN_PATH, map_location="cpu"))
        _lnn.eval()
        _gat = APHazardGATv2()
        _gat.load_state_dict(torch.load(GNN_PATH, map_location="cpu"))
        _gat.eval()
        lnn_model, gat_model = _lnn, _gat
        MODEL_MODE = "trained_lnn_gnn_cpu"
except Exception:
    MODEL_MODE = "physics_fallback"

def fetch_telemetry(district_row):
    name, lat, lon, _ = district_row
    try:
        r = requests.get(
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}&current=wind_speed_10m,pressure_msl&wind_speed_unit=kn&timezone=Asia%2FKolkata",
            timeout=5,
        )
        r.raise_for_status()
        cur = r.json().get("current", {})
        return {
            "source": "live_open_meteo",
            "district": name,
            "lat": lat,
            "lon": lon,
            "wind_kt": round(float(cur.get("wind_speed_10m", 12.0)), 1),
            "pressure_hpa": round(float(cur.get("pressure_msl", 1012.0)), 1),
        }
    except Exception:
        return {
            "source": "fallback_telemetry",
            "district": name,
            "lat": lat,
            "lon": lon,
            "wind_kt": 12.0,
            "pressure_hpa": 1012.0,
        }

STATE = {
    "phase": "OBSERVE -> COMPUTE -> PROPOSE -> AUTHORIZE",
    "authorization_status": "PENDING_OFFICER_AUTHORIZATION",
    "district": DISTRICTS[5][0] if len(DISTRICTS) > 5 else DISTRICTS[0][0],
    "lat": DISTRICTS[5][1] if len(DISTRICTS) > 5 else DISTRICTS[0][1],
    "lon": DISTRICTS[5][2] if len(DISTRICTS) > 5 else DISTRICTS[0][2],
    "wind_kt": 12.0,
    "pressure_hpa": 1012.0,
    "lead_hr": 12.0,
    "source": "initialized",
    "last_action": "System initialized",
    "forecast": {},
    "action_plan": [],
}

def compute_agent_state(st: dict) -> dict:
    w_in, p_in, lh = float(st["wind_kt"]), float(st["pressure_hpa"]), float(st["lead_hr"])
    if lnn_model is not None and gat_model is not None:
        x = torch.tensor([[w_in / 150.0, (p_in - 900.0) / 120.0, st["lat"] / 30.0, (st["lon"] - 70.0) / 30.0]], dtype=torch.float32)
        dt = torch.tensor([[lh / 6.0]], dtype=torch.float32)
        with torch.no_grad():
            pred, _, tau = lnn_model(x, dt)
            fc_w = max(0.0, round(float(pred[0, 0].item() * 150.0), 1))
            fc_p = round(float(pred[0, 1].item() * 120.0 + 900.0), 1)
            w_v = torch.full((N_DIST,), min(1.0, max(0.0, fc_w / 120.0)))
            p_v = torch.full((N_DIST,), min(1.0, max(0.0, (fc_p - 920.0) / 95.0)))
            risk_t, _ = gat_model(torch.stack([w_v, p_v, elev_norm], dim=-1), adj, river_mask)
            risk_vals = risk_t.tolist()
            tau_val = round(float(tau.mean().item()), 2)
    else:
        growth = 1.0 + 0.08 * math.sin(min(lh, 24.0) / 24.0 * math.pi / 2.0) if w_in >= 17 else 0.95
        fc_w = round(max(0.0, w_in * growth), 1)
        fc_p = round(max(870.0, p_in - max(0.0, (fc_w - w_in) * 0.45)), 1)
        risk_vals = [
            round(min(100.0, max(5.0, 42.0 * (fc_w / 100.0) + 25.0 * max(0.0, (1010.0 - fc_p) / 90.0) + 18.0 * float(elev_norm[i]))), 1)
            for i in range(N_DIST)
        ]
        tau_val = 1.85

    ranked = sorted(
        [{"district": DISTRICTS[i][0], "risk": round(float(risk_vals[i]), 1)} for i in range(N_DIST)],
        key=lambda item: item["risk"],
        reverse=True,
    )
    cat = imd_category(fc_w)
    st["forecast"] = {
        "lead_hr": lh,
        "wind_kt": fc_w,
        "wind_kmh": round(fc_w * 1.852, 1),
        "pressure_hpa": fc_p,
        "imd_category": cat,
        "tau_eff": tau_val,
        "top_risk_districts": ranked[:5],
    }
    if fc_w >= 64:
        st["action_plan"] = [
            f"Issue {cat} alert for {st['district']} and adjacent coastal mandals",
            "Pre-position NDRF/SDRF response teams and verify low-lying evacuation shelters",
            "Monitor river-basin discharge and coastal tidal surge gauges every 3 hours",
        ]
    elif fc_w >= 34:
        st["action_plan"] = [
            f"Issue {cat} advisory and suspend fishing operations off {st['district']}",
            "Alert district control rooms and inspect drainage/embankment points",
            "Track wind and pressure trend updates at next lead interval",
        ]
    else:
        st["action_plan"] = [
            f"Maintain routine meteorological watch for {st['district']} ({cat})",
            "Keep district emergency operations center on standard readiness",
            "Continue periodic telemetry polling",
        ]
    return st

STATE = compute_agent_state(STATE)

class AgentCommandRequest(BaseModel):
    prompt: str
    district: Optional[str] = None
    wind_kt: Optional[float] = None
    pressure_hpa: Optional[float] = None
    lead_hr: Optional[float] = None

class AuthorizationRequest(BaseModel):
    decision: str
    officer_note: Optional[str] = ""

app = FastAPI(title="ATLAS-Q Agentic AI Mission Control", version="2.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

@app.get("/health")
def health():
    return {
        "status": "ok",
        "engine": "ATLAS-Q Agentic AI",
        "model_mode": MODEL_MODE,
        "districts_count": N_DIST,
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

@app.get("/api/mission")
def get_mission():
    return {"status": "OK", "model_mode": MODEL_MODE, "state": compute_agent_state(STATE)}

@app.post("/api/agent/step")
def agent_step(req: AgentCommandRequest):
    global STATE
    text = (req.prompt or "").strip()
    low = text.lower()
    updates = []

    if re.search(r"\b(approve|authorize|proceed|confirm)\b", low) and len(low.split()) <= 4:
        STATE["authorization_status"] = "APPROVED_BY_OFFICER"
        STATE["last_action"] = f"Agent proposed actions APPROVED via prompt: '{text}'"
        return {"status": "APPROVED", "prompt": text, "updates": ["authorization->APPROVED"], "state": compute_agent_state(STATE)}

    if re.search(r"\b(abort|cancel|reject|halt)\b", low) and len(low.split()) <= 4:
        STATE["authorization_status"] = "ABORTED_BY_OFFICER"
        STATE["last_action"] = f"Agent proposed actions ABORTED via prompt: '{text}'"
        return {"status": "ABORTED", "prompt": text, "updates": ["authorization->ABORTED"], "state": compute_agent_state(STATE)}

    if req.district:
        d_row = resolve_district(req.district)
        obs = fetch_telemetry(d_row)
        STATE.update({k: v for k, v in obs.items()})
        updates.append(f"district->{d_row[0]}")
    elif any(k in low for k in DISTRICT_LOOKUP):
        d_row = resolve_district(low)
        obs = fetch_telemetry(d_row)
        STATE.update({k: v for k, v in obs.items()})
        updates.append(f"district->{d_row[0]}")

    if req.wind_kt is not None:
        STATE["wind_kt"] = float(req.wind_kt)
        STATE["source"] = "agent_parameter_override"
        updates.append(f"wind_kt->{STATE['wind_kt']}")
    else:
        mw = re.search(r"(\d+(?:\.\d+)?)\s*(?:kt|kts|knots)\b", low)
        if mw:
            STATE["wind_kt"] = float(mw.group(1))
            STATE["source"] = "agent_prompt_override"
            updates.append(f"wind_kt->{STATE['wind_kt']}")

    if req.pressure_hpa is not None:
        STATE["pressure_hpa"] = float(req.pressure_hpa)
        STATE["source"] = "agent_parameter_override"
        updates.append(f"pressure_hpa->{STATE['pressure_hpa']}")
    else:
        mp = re.search(r"(\d{3,4}(?:\.\d+)?)\s*hpa\b", low)
        if mp:
            STATE["pressure_hpa"] = float(mp.group(1))
            STATE["source"] = "agent_prompt_override"
            updates.append(f"pressure_hpa->{STATE['pressure_hpa']}")

    if req.lead_hr is not None:
        STATE["lead_hr"] = float(req.lead_hr)
        updates.append(f"lead_hr->{STATE['lead_hr']}")
    else:
        ml = re.search(r"(\d+(?:\.\d+)?)\s*(?:h|hr|hrs|hours)\b", low)
        if ml:
            STATE["lead_hr"] = float(ml.group(1))
            updates.append(f"lead_hr->{STATE['lead_hr']}")

    STATE["authorization_status"] = "PENDING_OFFICER_AUTHORIZATION"
    STATE["last_action"] = f"Agent ran OBSERVE -> COMPUTE -> PROPOSE for '{text or 'telemetry refresh'}'"
    compute_agent_state(STATE)
    return {
        "status": "PROPOSED_AWAITING_AUTHORIZATION",
        "prompt": text,
        "updates": updates,
        "model_mode": MODEL_MODE,
        "state": STATE,
    }

@app.post("/api/authorize")
def authorize(req: AuthorizationRequest):
    dec = (req.decision or "").strip().upper()
    if dec == "APPROVE":
        STATE["authorization_status"] = "APPROVED_BY_OFFICER"
        STATE["last_action"] = f"Officer APPROVED mission brief ({req.officer_note or 'no note'})"
    elif dec == "ABORT":
        STATE["authorization_status"] = "ABORTED_BY_OFFICER"
        STATE["last_action"] = f"Officer ABORTED mission brief ({req.officer_note or 'no note'})"
    else:
        return {"status": "INVALID_DECISION", "state": STATE}
    return {"status": STATE["authorization_status"], "state": compute_agent_state(STATE)}

@app.get("/", response_class=HTMLResponse)
def index():
    return """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>ATLAS-Q — Agentic AI Weather & Cyclone Intelligence</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0b111a; color: #e6edf3; margin: 0; padding: 24px; }
    .wrap { max-width: 980px; margin: 0 auto; }
    .card { background: #131c28; border: 1px solid #263547; border-radius: 10px; padding: 18px; margin-bottom: 16px; }
    .row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; }
    input, button { padding: 10px 14px; border-radius: 8px; border: 1px solid #334860; font-size: 14px; }
    input { flex: 1; min-width: 240px; background: #0b111a; color: #e6edf3; }
    button { background: #1f6feb; color: #fff; border: none; cursor: pointer; font-weight: 600; }
    button.approve { background: #238636; }
    button.abort { background: #da3633; }
    pre { background: #0b111a; padding: 14px; border-radius: 8px; overflow: auto; border: 1px solid #223042; font-size: 13px; }
    .badge { display: inline-block; padding: 4px 10px; border-radius: 999px; background: #1e2d3d; color: #79c0ff; font-size: 12px; font-weight: 600; }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <div class="badge">ATLAS-Q AGENTIC AI • OBSERVE → COMPUTE → PROPOSE → AUTHORIZE</div>
      <h1 style="margin:10px 0 6px;">Andhra Pradesh Cyclone & Weather Agentic AI</h1>
      <div style="color:#8b949e;font-size:14px;">Autonomous scenario evaluation, IMD classification, 16-district risk propagation, and officer-in-the-loop authorization.</div>
      <div class="row">
        <input id="promptInput" placeholder="e.g. Visakhapatnam 75 kt 965 hpa 12h or Nellore 80 kts 960 hpa 18 hr" />
        <button onclick="runAgent()">Run Agentic AI Step</button>
        <button onclick="refreshMission()" style="background:#30363d;">Refresh State</button>
      </div>
      <div class="row">
        <button class="approve" onclick="decide('APPROVE')">Officer Approve</button>
        <button class="abort" onclick="decide('ABORT')">Officer Abort</button>
      </div>
    </div>
    <div class="card">
      <h3 style="margin-top:0;">Live Mission & Agent State</h3>
      <pre id="output">Loading...</pre>
    </div>
  </div>
  <script>
    async function refreshMission() {
      const r = await fetch('/api/mission');
      document.getElementById('output').textContent = JSON.stringify(await r.json(), null, 2);
    }
    async function runAgent() {
      const prompt = document.getElementById('promptInput').value;
      const r = await fetch('/api/agent/step', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ prompt })
      });
      document.getElementById('output').textContent = JSON.stringify(await r.json(), null, 2);
    }
    async function decide(decision) {
      const r = await fetch('/api/authorize', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({ decision })
      });
      document.getElementById('output').textContent = JSON.stringify(await r.json(), null, 2);
    }
    refreshMission();
  </script>
</body>
</html>"""
