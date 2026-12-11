import React, { useState, useEffect } from 'react';
import { 
  Cpu, 
  Waves, 
  Play, 
  RefreshCw,
  Clock,
  MessageSquare,
  Send,
  Sliders,
  Zap,
  Download,
  ChevronDown,
  ChevronUp,
  CheckCircle2
} from 'lucide-react';
import { 
  fetchDisasterImpact, 
  runDisasterOptimization, 
  fetchFloodSimulation, 
  askDisasterCopilot,
  getReportCapXmlUrl,
  fetchAutomationStatus,
  triggerAutonomousScan
} from '../services/api';

const COPILOT_PRESETS = [
  "Assess Konaseema cyclone landfall impact and optimal shelter dispatch",
  "Which Andhra Pradesh districts intersect this cyclone scenario?",
  "Which locations have elevated lightning probability over the next 30 minutes?",
  "Which settlements intersect the simulated flood extent?"
];

export default function DisasterManagementPage({ regionMode = 'andhra_pradesh', voiceDirective = null }) {
  const [activeTab, setActiveTab] = useState('flood'); // 'flood', 'copilot', 'qsa'
  const [impactData, setImpactData] = useState(null);
  const [floodData, setFloodData] = useState(null);
  const [qsaResults, setQsaResults] = useState(null);

  // What-if sliders
  const [rainMult, setRainMult] = useState(1.2);
  const [surgeM, setSurgeM] = useState(1.8);
  const [simulatingFlood, setSimulatingFlood] = useState(false);

  // QSA states
  const [optimizing, setOptimizing] = useState(false);
  const [problemType, setProblemType] = useState('shelter_dispatch');

  // Copilot & Stress-Test states
  const [copilotQuery, setCopilotQuery] = useState(COPILOT_PRESETS[0]);
  const [copilotResponse, setCopilotResponse] = useState(null);
  const [askingCopilot, setAskingCopilot] = useState(false);
  const [stressTesting, setStressTesting] = useState(false);
  const [traceExpanded, setTraceExpanded] = useState(true);
  const [watcherStatus, setWatcherStatus] = useState(null);
  const [scanningWatcher, setScanningWatcher] = useState(false);

  useEffect(() => {
    fetchDisasterImpact().then(res => setImpactData(res.impact)).catch(() => {});
    fetchFloodSimulation(rainMult, surgeM).then(res => setFloodData(res.flood)).catch(() => {});
    fetchAutomationStatus().then(res => setWatcherStatus(res.watcher)).catch(() => {});
  }, []);

  useEffect(() => {
    if (!voiceDirective) return;
    const r = voiceDirective.rainfall_multiplier ?? rainMult;
    const s = voiceDirective.storm_surge_m ?? surgeM;
    setRainMult(r);
    setSurgeM(s);
    fetchFloodSimulation(r, s).then(res => setFloodData(res.flood)).catch(() => {});
    if (voiceDirective.qsa) {
      runDisasterOptimization(problemType, 12, 4).then(res => setQsaResults(res.solution)).catch(() => {});
    }
  }, [voiceDirective]);

  const handleTriggerAutonomousScan = async () => {
    try {
      setScanningWatcher(true);
      const res = await triggerAutonomousScan(rainMult);
      if (res.watcher_status) {
        setWatcherStatus(res.watcher_status);
      }
    } finally {
      setScanningWatcher(false);
    }
  };

  const handleRunFlood = async () => {
    try {
      setSimulatingFlood(true);
      const res = await fetchFloodSimulation(rainMult, surgeM);
      setFloodData(res.flood);
    } finally {
      setSimulatingFlood(false);
    }
  };

  const handleRunQSA = async () => {
    try {
      setOptimizing(true);
      const res = await runDisasterOptimization(problemType, 12, 4);
      setQsaResults(res.solution);
    } finally {
      setOptimizing(false);
    }
  };

  const handleAskCopilot = async (customQ, overrideRain = rainMult, overrideSurge = surgeM) => {
    const q = customQ || copilotQuery;
    if (!q.trim()) return;
    setCopilotQuery(q);
    try {
      setAskingCopilot(true);
      const res = await askDisasterCopilot(q, regionMode, overrideRain, overrideSurge);
      setCopilotResponse(res.copilot);
    } finally {
      setAskingCopilot(false);
    }
  };

  // 1-Click Konaseema Cyclone Landfall Stress-Test for Live Jury Demo
  const handleKonaseemaStressTest = async () => {
    const stressRain = 1.6;
    const stressSurge = 2.2;
    const stressPrompt = "Assess Konaseema cyclone landfall impact and optimal shelter dispatch";
    setRainMult(stressRain);
    setSurgeM(stressSurge);
    setCopilotQuery(stressPrompt);
    setActiveTab('copilot');
    setTraceExpanded(true);

    try {
      setStressTesting(true);
      const [floodRes, qsaRes, copilotRes] = await Promise.all([
        fetchFloodSimulation(stressRain, stressSurge),
        runDisasterOptimization('shelter_dispatch', 12, 4),
        askDisasterCopilot(stressPrompt, 'andhra_pradesh', stressRain, stressSurge)
      ]);
      if (floodRes?.flood) setFloodData(floodRes.flood);
      if (qsaRes?.solution) setQsaResults(qsaRes.solution);
      if (copilotRes?.copilot) setCopilotResponse(copilotRes.copilot);
    } finally {
      setStressTesting(false);
    }
  };

  const provenanceBadgeStyle = (prov) => {
    if (prov === 'REAL') return 'bg-[#D3E4B7] text-[#28191D]';
    if (prov === 'PREDICTED') return 'bg-sky-100 text-sky-900';
    if (prov === 'DERIVED') return 'bg-amber-100 text-amber-900';
    return 'bg-[#F4E3E6] text-[#A51F52]';
  };

  return (
    <div className="space-y-8">
      {/* 03 Header */}
      <section className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex items-center space-x-2 glass-pill text-[#28191D] text-xs font-mono font-bold px-3.5 py-1.5 rounded-full uppercase tracking-wider shadow-xs">
            <span className="w-2 h-2 rounded-full bg-[#A51F52]"></span>
            <span>03. Disaster Simulation Lab</span>
            <span>•</span>
            <span>Hydrological Flood + Agentic Copilot + QSA</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleKonaseemaStressTest}
              disabled={stressTesting}
              className="inline-flex items-center space-x-1.5 bg-[#A51F52] hover:bg-[#8e1945] text-white font-bold text-xs px-4 py-1.5 rounded-full transition shadow-sm"
              title="Set 1.6x Rain, 2.2m Surge, Run QSA & Agentic Copilot Briefing"
            >
              {stressTesting ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5 text-amber-300" />}
              <span>Konaseema Cyclone Landfall Stress-Test</span>
            </button>

            <a
              href={getReportCapXmlUrl('Konaseema')}
              download
              className="inline-flex items-center space-x-1.5 bg-white border border-[#EBDCD8] hover:bg-[#FFF3F0] text-[#28191D] font-mono font-bold text-xs px-3.5 py-1.5 rounded-full transition shadow-xs"
              title="Download OASIS CAP v1.2 XML Alert"
            >
              <Download className="w-3.5 h-3.5 text-[#A51F52]" />
              <span>Export NDMA CAP-XML</span>
            </a>

            <div className="flex items-center space-x-1.5 text-xs font-mono text-[#735E60] glass-pill px-3 py-1 rounded-full">
              <Clock className="w-3.5 h-3.5" />
              <span>What-If Lab</span>
            </div>
          </div>
        </div>

        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6 pb-4 border-b border-[#EBDCD8]">
          <div className="max-w-3xl space-y-2">
            <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight text-[#28191D] font-headline lowercase">
              disaster simulation lab.
            </h1>
            <p className="text-base sm:text-lg text-[#735E60] font-sans leading-relaxed">
              Run interactive SCS-CN river-basin flood simulations, inspect the 4-step Agentic Disaster Copilot tool trace, 
              export OASIS CAP-XML alerts, and benchmark Quantum-Inspired shelter allocation.
            </p>
          </div>

          <div className="inline-flex flex-wrap p-1.5 glass-panel rounded-full shadow-xs gap-1">
            <button
              onClick={() => setActiveTab('flood')}
              className={`flex items-center space-x-1.5 px-4 py-2 rounded-full text-xs font-bold uppercase tracking-wider transition ${
                activeTab === 'flood' ? 'bg-[#A51F52] text-white shadow-xs' : 'text-[#735E60] hover:text-[#28191D]'
              }`}
            >
              <Waves className="w-3.5 h-3.5" />
              <span>Flood &amp; What-If Lab</span>
            </button>
            <button
              onClick={() => setActiveTab('copilot')}
              className={`flex items-center space-x-1.5 px-4 py-2 rounded-full text-xs font-bold uppercase tracking-wider transition ${
                activeTab === 'copilot' ? 'bg-[#A51F52] text-white shadow-xs' : 'text-[#735E60] hover:text-[#28191D]'
              }`}
            >
              <MessageSquare className="w-3.5 h-3.5" />
              <span>Disaster Copilot</span>
            </button>
            <button
              onClick={() => setActiveTab('qsa')}
              className={`flex items-center space-x-1.5 px-4 py-2 rounded-full text-xs font-bold uppercase tracking-wider transition ${
                activeTab === 'qsa' ? 'bg-[#A51F52] text-white shadow-xs' : 'text-[#735E60] hover:text-[#28191D]'
              }`}
            >
              <Cpu className="w-3.5 h-3.5" />
              <span>QSA Optimization</span>
            </button>
          </div>
        </div>
      </section>

      {/* ========================================================================= */}
      {/* TAB 1: HYDROLOGICAL FLOOD & WHAT-IF SIMULATION */}
      {/* ========================================================================= */}
      {activeTab === 'flood' && (
        <div className="space-y-6">
          <div className="glass-panel rounded-3xl p-6 space-y-4">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-3 border-b border-[#EBDCD8]">
              <div className="flex items-center space-x-2">
                <Sliders className="w-4 h-4 text-[#A51F52]" />
                <h3 className="text-lg font-bold text-[#28191D] font-headline lowercase">
                  hydrological what-if parameters (ap delta basins).
                </h3>
              </div>
              <span className="text-[10px] font-mono font-bold px-2.5 py-1 rounded-full bg-[#D3E4B7] text-[#28191D]">
                {floodData?.data_provenance || 'SIMULATED (SCS-CN Runoff)'}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-3 gap-6 items-center">
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs font-mono">
                  <span className="text-[#735E60]">Rainfall Intensity Multiplier:</span>
                  <strong className="text-[#A51F52]">{rainMult}x</strong>
                </div>
                <input
                  type="range"
                  min="0.6"
                  max="2.2"
                  step="0.1"
                  value={rainMult}
                  onChange={(e) => setRainMult(parseFloat(e.target.value))}
                  className="w-full accent-[#A51F52]"
                />
              </div>

              <div className="space-y-1.5">
                <div className="flex justify-between text-xs font-mono">
                  <span className="text-[#735E60]">Coastal Storm Surge Tailwater:</span>
                  <strong className="text-[#A51F52]">{surgeM} m</strong>
                </div>
                <input
                  type="range"
                  min="0.0"
                  max="3.5"
                  step="0.2"
                  value={surgeM}
                  onChange={(e) => setSurgeM(parseFloat(e.target.value))}
                  className="w-full accent-[#A51F52]"
                />
              </div>

              <div className="flex justify-end">
                <button
                  onClick={handleRunFlood}
                  disabled={simulatingFlood}
                  className="inline-flex items-center space-x-2 bg-[#A51F52] hover:bg-[#8e1945] text-white font-bold text-xs uppercase tracking-wider px-5 py-2.5 rounded-full transition shadow-sm"
                >
                  {simulatingFlood ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-white" />}
                  <span>Run Flood Simulation</span>
                </button>
              </div>
            </div>
          </div>

          {floodData && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {floodData.basins?.map((b) => (
                <div key={b.basin_id} className="glass-panel rounded-3xl p-6 space-y-4">
                  <div className="pb-2 border-b border-[#F4E3E6]">
                    <span className="text-[10px] font-mono font-bold text-[#A51F52] uppercase">{b.basin_id}</span>
                    <h4 className="text-base font-bold text-[#28191D]">{b.name}</h4>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-xs font-mono">
                    <div className="glass-panel p-3 rounded-2xl border border-white/60">
                      <span className="text-[10px] text-[#735E60] block font-sans">PEAK DEPTH</span>
                      <strong className="text-xl text-[#A51F52]">{b.peak_water_depth_m} m</strong>
                    </div>
                    <div className="glass-panel p-3 rounded-2xl border border-white/60">
                      <span className="text-[10px] text-[#735E60] block font-sans">INUNDATED AREA</span>
                      <strong className="text-xl text-[#28191D]">{b.peak_inundated_area_km2} km²</strong>
                    </div>
                  </div>

                  <div className="space-y-1 text-xs">
                    <span className="font-bold text-[#28191D] block">24h Progression (T+0h → T+24h):</span>
                    <div className="flex items-end space-x-1.5 h-16 pt-2">
                      {b.progression?.map((p, i) => (
                        <div key={i} className="flex-1 flex flex-col items-center space-y-1">
                          <div
                            className="w-full bg-[#A51F52]/80 rounded-t-md transition-all"
                            style={{ height: `${Math.max(8, (p.water_depth_m / 3.5) * 48)}px` }}
                            title={`${p.hour_label}: ${p.water_depth_m}m (±${p.uncertainty_depth_m}m)`}
                          ></div>
                          <span className="text-[9px] font-mono text-[#735E60]">{p.hour_label}</span>
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="pt-2 border-t border-[#F4E3E6] text-[11px] text-[#735E60] space-y-1">
                    <div><strong className="text-[#28191D]">Settlements:</strong> {b.exposed_settlements?.join(', ')}</div>
                    <div><strong className="text-[#28191D]">Roads:</strong> {b.exposed_roads?.join(', ')}</div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 2: AGENTIC ATLAS-Q DISASTER COPILOT */}
      {/* ========================================================================= */}
      {activeTab === 'copilot' && (
        <div className="glass-panel rounded-3xl p-6 lg:p-8 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-4 border-b border-[#EBDCD8]">
            <div className="space-y-1">
              <h3 className="text-2xl font-bold text-[#28191D] font-headline lowercase">
                atlas-q agentic disaster copilot.
              </h3>
              <p className="text-xs text-[#735E60]">
                4-step tool-orchestrated workflow: Intent Decomposition → Deterministic Model Tools → Open-Source LLM / RAG Synthesis → Guardrail Validation.
              </p>
            </div>
            <span className="text-[10px] font-mono font-bold px-3 py-1 rounded-full bg-[#D3E4B7] text-[#28191D] shrink-0">
              ACTIVE SCENARIO: {rainMult}x RAIN / {surgeM}m SURGE
            </span>
          </div>

          <div className="flex flex-wrap gap-2">
            {COPILOT_PRESETS.map((q, idx) => (
              <button
                key={idx}
                onClick={() => handleAskCopilot(q)}
                className="text-xs px-3.5 py-1.5 rounded-full glass-pill hover:bg-white text-[#28191D] font-medium transition text-left"
              >
                {q}
              </button>
            ))}
          </div>

          <div className="flex items-center space-x-3">
            <input
              type="text"
              value={copilotQuery}
              onChange={(e) => setCopilotQuery(e.target.value)}
              onKeyDown={(e) => e.key === 'Enter' && handleAskCopilot()}
              placeholder="Ask about AP districts, 30m lightning risk, flood settlements, or QSA shelters..."
              className="flex-1 glass-panel rounded-2xl px-4 py-3 text-sm text-[#28191D] focus:outline-none border border-white/70"
            />
            <button
              onClick={() => handleAskCopilot()}
              disabled={askingCopilot || stressTesting}
              className="inline-flex items-center space-x-2 bg-[#A51F52] hover:bg-[#8e1945] text-white font-bold text-xs uppercase tracking-wider px-5 py-3.5 rounded-2xl transition shadow-sm"
            >
              {(askingCopilot || stressTesting) ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
              <span>Ask Copilot</span>
            </button>
          </div>

          {/* Autonomous Sentinel & Agent Trace Status Bar */}
          <div className="glass-panel rounded-2xl p-4 border border-white/70 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center space-x-3">
              <span className={`inline-flex items-center space-x-1.5 px-2.5 py-1 rounded-full text-[10px] font-mono font-bold ${watcherStatus?.active ? 'bg-emerald-100 text-emerald-800 border border-emerald-200' : 'bg-amber-100 text-amber-800 border border-amber-200'}`}>
                <span className={`w-2 h-2 rounded-full ${watcherStatus?.active ? 'bg-emerald-500 animate-pulse' : 'bg-amber-500'}`} />
                <span>AUTONOMOUS SENTINEL: {watcherStatus?.active ? 'ACTIVE' : 'STANDBY'}</span>
              </span>
              <span className="text-xs font-mono text-[#735E60]">
                Scans: {watcherStatus?.scan_count ?? 0} | Drafts: {watcherStatus?.alert_drafts_count ?? 0}
              </span>
            </div>
            <button
              onClick={handleTriggerAutonomousScan}
              disabled={scanningWatcher}
              className="inline-flex items-center space-x-1.5 px-3.5 py-2 rounded-xl bg-[#28191D] hover:bg-[#3d282e] text-white text-xs font-mono font-bold transition"
            >
              {scanningWatcher ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Zap className="w-3.5 h-3.5" />}
              <span>Trigger Autonomous Scan</span>
            </button>
          </div>

          {/* Visible Agentic Tool-Call Trace Card */}
          {copilotResponse?.agent_trace && (
            <div className="glass-panel rounded-2xl p-4 border border-white/70 space-y-3">
              <button
                onClick={() => setTraceExpanded(!traceExpanded)}
                className="w-full flex items-center justify-between text-xs font-mono font-bold uppercase tracking-wider text-[#28191D]"
              >
                <span className="flex items-center space-x-2">
                  <CheckCircle2 className="w-4 h-4 text-[#A51F52]" />
                  <span>Agentic Tool-Call Trace ({copilotResponse.agent_trace.length} Steps)</span>
                </span>
                {traceExpanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
              </button>

              {traceExpanded && (
                <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5 pt-1">
                  {copilotResponse.agent_trace.map((stepObj) => (
                    <div key={stepObj.step} className="p-3 rounded-xl bg-white/75 border border-[#EBDCD8] space-y-1.5 text-xs">
                      <div className="flex items-center justify-between font-mono text-[10px]">
                        <span className="font-bold text-[#28191D]">[{stepObj.step}] {stepObj.tool}</span>
                        <span className="text-[#735E60]">{stepObj.latency_ms} ms</span>
                      </div>
                      <p className="text-[11px] text-[#735E60] leading-snug">{stepObj.summary}</p>
                      <span className={`inline-block text-[9px] font-mono font-bold px-2 py-0.5 rounded-full ${provenanceBadgeStyle(stepObj.provenance)}`}>
                        {stepObj.provenance}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Grounded Answer */}
          {copilotResponse && (
            <div className="glass-panel rounded-2xl p-6 border border-white/70 space-y-4">
              <div className="text-sm text-[#28191D] leading-relaxed font-sans">
                {copilotResponse.answer}
              </div>

              <div className="pt-3 border-t border-[#F4E3E6] space-y-2">
                <span className="text-[10px] font-mono font-bold uppercase tracking-wider text-[#735E60] block">
                  Retrieved Evidence &amp; Provenance ({copilotResponse.validation?.synthesizer})
                </span>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs font-mono">
                  {copilotResponse.evidence?.map((ev, i) => (
                    <div key={i} className="p-2.5 rounded-xl glass-pill space-y-0.5">
                      <div className="font-bold text-[#A51F52]">{ev.source}</div>
                      <div className="text-[10px] text-[#735E60]">{ev.provenance}</div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="p-3 rounded-xl bg-[#F4E3E6]/60 text-[11px] text-[#28191D]">
                {copilotResponse.disclaimer}
              </div>
            </div>
          )}
        </div>
      )}

      {/* ========================================================================= */}
      {/* TAB 3: QUANTUM-INSPIRED OPTIMIZATION (QSA) */}
      {/* ========================================================================= */}
      {activeTab === 'qsa' && (
        <div className="glass-panel rounded-3xl p-6 lg:p-8 space-y-6">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 pb-4 border-b border-[#EBDCD8]">
            <div>
              <h3 className="text-2xl font-bold text-[#28191D] font-headline lowercase">
                quantum-inspired simulated annealing (qsa).
              </h3>
              <p className="text-xs text-[#735E60]">
                Solves emergency shelter &amp; rescue dispatch on classical CPU via transverse-field quantum tunneling.
              </p>
            </div>
            <div className="flex items-center space-x-3">
              <select
                value={problemType}
                onChange={(e) => setProblemType(e.target.value)}
                className="glass-panel rounded-2xl px-4 py-2 text-xs font-semibold text-[#28191D]"
              >
                <option value="shelter_dispatch">Shelter Capacity &amp; Evacuee Allocation</option>
                <option value="rescue_units">Rescue Boat &amp; NDRF Team Placement</option>
                <option value="relief_logistics">Essential Supply Chains</option>
              </select>
              <button
                onClick={handleRunQSA}
                disabled={optimizing}
                className="inline-flex items-center space-x-2 bg-[#A51F52] hover:bg-[#8e1945] text-white font-bold text-xs uppercase tracking-wider px-5 py-2 rounded-full transition"
              >
                {optimizing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5 fill-white" />}
                <span>Run QSA</span>
              </button>
            </div>
          </div>

          {qsaResults ? (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="glass-panel p-5 rounded-2xl border border-white/60">
                <span className="text-[10px] font-mono font-bold text-[#735E60] block">QSA ENERGY SCORE</span>
                <strong className="text-2xl font-mono text-[#A51F52]">{qsaResults.quantum_inspired_solution?.objective_energy_score?.toFixed(4)}</strong>
                <span className="text-[11px] block text-[#735E60]">Runtime: {qsaResults.quantum_inspired_solution?.execution_time_ms} ms</span>
              </div>
              <div className="glass-panel p-5 rounded-2xl border border-white/60">
                <span className="text-[10px] font-mono font-bold text-[#735E60] block">CLASSICAL SA BASELINE</span>
                <strong className="text-2xl font-mono text-[#28191D]">{qsaResults.classical_baseline?.objective_energy_score?.toFixed(4)}</strong>
                <span className="text-[11px] block text-[#735E60]">Runtime: {qsaResults.classical_baseline?.execution_time_ms} ms</span>
              </div>
              <div className="p-5 rounded-2xl bg-[#D3E4B7]/80 border border-[#c4db9e]">
                <span className="text-[10px] font-mono font-bold text-[#28191D] block">COVERAGE GAIN VS GREEDY</span>
                <strong className="text-2xl font-mono text-[#28191D]">+{qsaResults.comparison_metrics?.energy_improvement_pct}%</strong>
                <span className="text-[11px] block text-[#28191D]">Classical CPU Execution</span>
              </div>
            </div>
          ) : (
            <div className="text-center py-8 text-xs text-[#735E60]">
              Click <strong>Run QSA</strong> to execute the classical-CPU quantum-inspired allocation benchmark.
            </div>
          )}

          {impactData?.shelters && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4 pt-2">
              {impactData.shelters.slice(0, 3).map((s) => (
                <div key={s.id} className="glass-panel p-4 rounded-2xl border border-white/60 text-xs space-y-1">
                  <div className="font-bold text-[#28191D]">{s.name}</div>
                  <div className="text-[#735E60] font-mono">{s.district}</div>
                  <div>Occupancy: <strong>{s.current_occupancy} / {s.capacity_persons}</strong></div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
