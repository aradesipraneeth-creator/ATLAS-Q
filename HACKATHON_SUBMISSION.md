# ATLAS-Q — Hackathon Submission & Project Document

> **Tagline:** *Atmospheric intelligence. Disaster preparedness. Smarter decisions.*  
> **Repository:** https://github.com/aradesipraneeth-creator/ATLAS-Q

---

## 1. Team & Member Details *(Fill In Before Submission)*

| Role | Member Name | Email / GitHub | Core Responsibility |
| :--- | :--- | :--- | :--- |
| **Team Lead / Systems Architect** | `[Your Name]` | `@aradesipraneeth-creator` | End-to-end architecture, FastAPI backend, Render deployment |
| **AI / ML Engineer** | `[Member 2 Name]` | `[GitHub / Email]` | Liquid Neural Network (CfC) & Geographic ST-GAT (GNN) engines |
| **Geospatial & Frontend Engineer** | `[Member 3 Name]` | `[GitHub / Email]` | CesiumJS 3D India Globe, Glassmorphism UI, 4-page React SPA |
| **Hydrology & Optimization Lead** | `[Member 4 Name]` | `[GitHub / Email]` | SCS-CN Flood Lab, Disaster Copilot RAG, QSA Allocation Solver |

---

## 2. Project Overview

### Project Title
**ATLAS-Q** — *National AI-Powered Atmospheric Intelligence & Predictive Disaster Simulation Platform*

### Problem Statement
Extreme convective thunderstorms, lightning, tropical cyclones, and flash floods cause severe loss of life and infrastructure damage across India every year. While national meteorological agencies publish macro-scale bulletins, state and district disaster managers often lack an integrated, location-specific decision workspace that connects **continuous-time storm evolution**, **river-basin spatial propagation**, **hydrological inundation**, and **constrained emergency resource allocation** in one reproducible interface.

### Target Users
1. **State & District Disaster Management Authorities (SDMA / DDMA)**: District collectors and emergency operations centers (EOCs) in high-risk coastal regions (piloted on **Andhra Pradesh's 16 coastal and river-basin districts**).
2. **Meteorological & Hydrological Analysts**: Researchers evaluating localized nowcasting (15m–60m lightning & rainfall) and river-basin flood susceptibility.
3. **Emergency Logistics Planners (NDRF / SDRF)**: Teams staging rescue boats, shelters, and relief supplies prior to cyclone landfall or extreme rainfall.

### Abstract
**ATLAS-Q** is a full-stack atmospheric intelligence and disaster simulation prototype combining four connected capabilities across a 4-page **Atmospheric Glass Intelligence** web platform:
1. **Earth Intelligence (3D India Globe)**: A real interactive CesiumJS 3D globe focused on India (`25 km` national scope) with a high-detail **Andhra Pradesh Pilot** (`4 km` district, mandal, and river-basin resolution), Esri World Satellite imagery, and a 35-state/UT GeoJSON boundary dataset.
2. **Predictive Intelligence (LNN + GNN)**: An experimental **Closed-form Continuous-time (CfC) Liquid Neural Network** for causal temporal nowcasting (`+15m`, `+30m`, `+60m`) paired with a **2-Layer Spatiotemporal Graph Attention Network (ST-GAT)** modeling 16 AP districts connected by spatial adjacency and 8 directed river edges (Godavari, Krishna, Pennar, Nagavali).
3. **Disaster Simulation Lab (Flood + Copilot + QSA)**: An interactive **SCS-CN hydrological flood simulator** with rainfall and storm-surge what-if sliders, an evidence-grounded **ATLAS-Q Disaster Copilot** citing model IDs and timestamps, and a classical-CPU **Quantum-Inspired Simulated Annealing (QSA)** solver benchmarked against Classical SA and Greedy baselines.
4. **ATLAS-Q Research & Evaluation**: Transparent replay benchmark metrics (POD/FAR/CSI, track error, flood IoU, ablation vs. Persistence and Linear Ridge) with explicit disclosure of prototype boundaries.

---

## 3. Working Prototype: Features & Limitations

### Implemented & Verified Features
* **3D CesiumJS India Globe (`Globe3D.jsx`)**: Real satellite imagery (Esri World Imagery + CARTO Voyager fallback), 35-state/UT India GeoJSON (`india_states.geojson`), 12 major Indian cities, 3 zoom presets (`Reset to India`, `Regional View`, `Local View`), and seamless `3D Globe` ↔ `2D Radar` fallback.
* **All India & Andhra Pradesh Pilot Modes**: Smooth camera transition and district-level inspection across 16 AP districts, pilot mandals, and critical infrastructure.
* **Liquid Neural Network (`lnn_service.py` + `lnn_cfc_v1.json`)**: Causal continuous-time state integration with adaptive liquid time constants ($\tau_{\text{eff}}$) and chronological `70/15/15` split documentation.
* **Geographic Graph Neural Network (`gnn_service.py`)**: Physically justified spatial + directed river-basin graph producing district hazard scores, localized lightning probabilities, and flood susceptibility.
* **Hydrological Flood Lab (`flood_service.py`)**: Interactive 24-hour flood progression (`T+0h` to `T+24h`) across Godavari Delta, Krishna Delta, and Pennar Lower Basin with water-depth estimates and exposed settlements/roads.
* **ATLAS-Q Disaster Copilot (`copilot_service.py`)**: Grounded Q&A over live LNN, GNN, Cyclone, Flood, and QSA outputs with provenance tags (`REAL`, `DERIVED`, `PREDICTED`, `SIMULATED`) and safety disclaimers.
* **Quantum-Inspired Optimization (`optimization_service.py`, `disaster_service.py`)**: Real classical-CPU QSA with transverse-field tunneling compared fairly against Classical SA, Greedy, and Random search.
* **Reports & Automated Tests**: RFC-4180 CSV export, printable HTML report, and 6 passing Python unit tests (`tests/test_intelligence_pipeline.py`).

### Honest Limitations
1. **Prototype Training Data**: Current LNN weights (`lnn_cfc_v1.json`) and ST-GAT parameters are calibrated on deterministic replay scenarios rather than multi-year archived IMD Doppler volumetric or INSAT-3D HDF5 archives.
2. **Hydrological Simplification**: Flood depths use USDA-NRCS SCS Curve Number runoff and topographic concentration rather than a full 2D shallow-water hydrodynamic PDE solver (e.g., HEC-RAS / LISFLOOD-FP).
3. **Advisory Boundary**: ATLAS-Q is a research and decision-support prototype; it never replaces official IMD cyclone bulletins or NDMA/SDMA evacuation orders.

---

## 4. Tech Stack, Hardware & Dependencies

* **Frontend**: React `18.3.1`, Vite `6.0.7`, Tailwind CSS `3.4.17`, Lucide React `0.469.0`, CesiumJS `1.120` (loaded via CDN to keep builds under Render's 512 MB RAM ceiling).
* **Backend**: Python `3.11+`, FastAPI `0.115.6`, Uvicorn `0.34.0`, Pydantic `2.10.4` + Python standard library (`math`, `json`, `random`, `datetime`) — zero heavy GPU or quantum hardware dependencies.
* **Hardware Requirements**: Runs on any standard laptop CPU or free-tier cloud container (512 MB RAM, 0.1–1 vCPU). No GPU or physical quantum computer required.

---

## 5. GitHub & Local Setup Steps

* **GitHub Repository**: https://github.com/aradesipraneeth-creator/ATLAS-Q
* **Quick Local Setup**:
```bash
# 1. Clone repository
git clone https://github.com/aradesipraneeth-creator/ATLAS-Q.git
cd ATLAS-Q

# 2. Install Python backend dependencies
pip install -r requirements.txt

# 3. Install & build React frontend
npm --prefix frontend install
npm --prefix frontend run build

# 4. Run automated unit tests
python -m unittest discover -s tests -p "test_*.py" -v

# 5. Start unified FastAPI + SPA server
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8000
# Open http://localhost:8000
```

---

## 6. 5-Minute Hackathon Demo Video Script (Target: 4m 40s)

Structured directly around the **Screening Weights** (*Problem Relevance 25%, Prototype Credibility 25%, 48-Hour Feasibility 20%, Technical Clarity 20%, Originality 10%*):

### **[0:00 – 0:50] Hook & Problem Relevance (25% Weight)**
* **Visual**: Title slide → Open **Page 01: Earth Intelligence** showing the **3D India Globe** with Esri satellite imagery, 35-state India GeoJSON borders, Cyclone Remal in the Bay of Bengal, and storm cells over India.
* **Voiceover**: *"Every year, severe thunderstorms and cyclones strike India's coastline, yet district emergency teams still struggle to connect macro weather bulletins to local river-basin flooding and shelter logistics. Meet ATLAS-Q: a national atmospheric intelligence platform with a high-detail Andhra Pradesh pilot."*
* **Action**: Click **Andhra Pradesh Pilot** in the header — camera smoothly flies from All India (`4,800 km`) down to Andhra Pradesh (`920 km`), revealing the 16 AP districts and blue river-basin edges. Click **Konaseema** or **Krishna** to show its district hazard card.

### **[0:50 – 2:00] Technical Clarity & Originality: LNN + GNN (20% + 10% Weights)**
* **Visual**: Navigate to **Page 02: Predictive Intelligence**.
* **Voiceover**: *"ATLAS-Q introduces two research engines running purely on lightweight CPU architecture: First, our Closed-form Continuous-time Liquid Neural Network integrates causal sequences from T-60m to T-0 with adaptive liquid time constants $\tau_{\text{eff}}$ to output 15, 30, and 60-minute lightning and rainfall outlooks."*
* **Action**: Switch to the **GNN Spatial Graph** tab.
* **Voiceover**: *"Second, our 2-layer Spatiotemporal Graph Attention Network connects 16 AP districts using spatial proximity and 8 directed upstream-to-downstream river edges across the Godavari, Krishna, and Pennar basins—capturing how upstream rainfall drives downstream delta risk."*
* **Action**: Briefly click **Cyclone & Lightning** tab to show IMD track waypoints and 2σ lightning jump detection.

### **[2:00 – 3:25] Prototype Credibility: Flood Lab, Copilot & QSA (25% Weight)**
* **Visual**: Navigate to **Page 03: Disaster Simulation Lab**.
* **Voiceover**: *"Next, we turn predictions into actionable simulations. In our Hydrological Flood Lab, we adjust rainfall intensity to 1.6x and coastal storm surge to 2.2 meters, then run the SCS Curve Number simulation to see 24-hour flood progression, peak water depth, and exposed settlements in the Godavari and Krishna deltas."*
* **Action**: Switch to **Disaster Copilot** tab and click `"Which Andhra Pradesh districts intersect this cyclone scenario?"`.
* **Voiceover**: *"Our evidence-grounded Disaster Copilot answers location-specific questions using only live model outputs—always citing exact model IDs, timestamps, and provenance tags, and never issuing unauthorized evacuation orders."*
* **Action**: Switch to **QSA Optimization** tab and click **Run QSA**.
* **Voiceover**: *"Finally, our classical-CPU Quantum-Inspired Simulated Annealing solver optimizes emergency shelter allocation and benchmarks itself live against Classical Simulated Annealing and Greedy baselines."*

### **[3:25 – 4:15] 48-Hour Feasibility & Honest Evaluation (20% Weight)**
* **Visual**: Navigate to **Page 04: ATLAS-Q Research**.
* **Voiceover**: *"Everything you just saw runs on a single lightweight FastAPI + React/Vite container with zero GPU or quantum hardware dependencies—making it 100% feasible to build, test, and deploy on Render within 48 hours. We also include a transparent Evaluation Pipeline comparing LNN+GNN against Persistence and Linear Ridge baselines, along with honest prototype disclosures."*

### **[4:15 – 4:40] Closing & Call to Action**
* **Visual**: Return briefly to **Page 01: 3D India Globe** + GitHub repo screen.
* **Voiceover**: *"ATLAS-Q: Monitor on a real 3D Earth, Forecast with LNNs and GNNs, Simulate floods and optimize response, and Understand every uncertainty. Thank you."*
