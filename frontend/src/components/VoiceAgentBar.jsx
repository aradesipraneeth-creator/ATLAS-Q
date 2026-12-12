import React, { useState, useRef } from 'react';
import { Mic, MicOff, Volume2, VolumeX, Sparkles, Loader2, X, CheckCircle2 } from 'lucide-react';
import { sendVoiceCommand } from '../services/api';

const VOICE_PRESETS = [
  "Zoom into Andhra Pradesh map and show river risk",
  "Simulate 1.8x rain and 2.5m surge in Kakinada & optimize shelters",
  "What is IMD Red Alert rainfall threshold and how does LNN help?",
  "Run live Open-Meteo weather scan and export CAP alert",
];

export default function VoiceAgentBar({ onExecuteActions }) {
  const [listening, setListening] = useState(false);
  const [ttsEnabled, setTtsEnabled] = useState(true);
  const [transcript, setTranscript] = useState('');
  const [processing, setProcessing] = useState(false);
  const [lastResult, setLastResult] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [pendingApproval, setPendingApproval] = useState(null);
  const [authStatusMsg, setAuthStatusMsg] = useState(null);
  const recognitionRef = useRef(null);

  const speakText = (text) => {
    if (!ttsEnabled || !text || typeof window === 'undefined' || !window.speechSynthesis) return;
    try {
      window.speechSynthesis.cancel();
      const utter = new SpeechSynthesisUtterance(text);
      utter.rate = 1.03;
      window.speechSynthesis.speak(utter);
    } catch {
      // Ignore TTS errors on unsupported browsers
    }
  };

  const handleApprove = () => {
    if (!pendingApproval) return;
    if (window.executeAtlasActions) {
      window.executeAtlasActions(pendingApproval.ui_actions_on_confirm || []);
    }
    setAuthStatusMsg('✔ Authorized by Officer');
    setPendingApproval(null);
    speakText('Authorization confirmed. Executing dispatch protocol now.');
    setTimeout(() => setAuthStatusMsg(null), 4000);
  };

  const handleCancelApproval = () => {
    setPendingApproval(null);
    setAuthStatusMsg('✖ Action Cancelled by Officer');
    setTimeout(() => setAuthStatusMsg(null), 3000);
  };

  const runCommand = async (text) => {
    const clean = (text || '').trim();
    if (!clean) return;
    if (pendingApproval && /^(yes|proceed|yes,?\s*proceed|approve)$/i.test(clean)) {
      handleApprove();
      return;
    }
    setTranscript(clean);
    setProcessing(true);
    try {
      const res = await sendVoiceCommand(clean);
      setLastResult(res);
      setDrawerOpen(true);
      if (res.pending_approval) {
        setPendingApproval(res.pending_approval);
      }
      if (onExecuteActions) {
        onExecuteActions(res);
      }
      if (res.spoken_summary) {
        speakText(res.spoken_summary);
      }
    } catch (err) {
      const msg = 'Please be clear and try again — reconnecting to ATLAS-Q sensors...';
      setLastResult({ error: msg });
      setDrawerOpen(true);
      speakText(msg);
    } finally {
      setProcessing(false);
    }
  };

  const toggleMic = () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) {
      setDrawerOpen(true);
      setLastResult({ error: 'Web Speech API not supported in this browser. Use a preset chip below.' });
      return;
    }

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    const rec = new SpeechRec();
    rec.lang = 'en-IN';
    rec.interimResults = true;
    rec.maxAlternatives = 1;
    recognitionRef.current = rec;

    rec.onresult = (event) => {
      let interim = '';
      let finalTxt = '';
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0].transcript;
        if (event.results[i].isFinal) finalTxt += piece;
        else interim += piece;
      }
      setTranscript(finalTxt || interim);
      if (finalTxt.trim()) {
        setListening(false);
        runCommand(finalTxt.trim());
      }
    };
    rec.onerror = (ev) => {
      setListening(false);
      if (ev?.error === 'no-speech' || ev?.error === 'aborted') {
        const msg = "Please be clear — I didn't catch that. Please repeat your question.";
        setLastResult({ error: msg });
        setDrawerOpen(true);
        speakText(msg);
      }
    };
    rec.onend = () => setListening(false);

    setListening(true);
    rec.start();
  };

  return (
    <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-50 w-[95vw] max-w-3xl space-y-2">
      {/* Officer-in-the-Loop Authorization Card */}
      {pendingApproval && (
        <div className="rounded-2xl p-4 border-2 border-[#A51F52] shadow-2xl bg-[#28191D] text-white space-y-2.5 text-xs">
          <div className="flex items-center justify-between font-mono font-bold text-[#F4E3E6]">
            <span>🛡️ OFFICER AUTHORIZATION REQUIRED: {pendingApproval.title}</span>
          </div>
          <div className="space-y-1 text-[11px] leading-relaxed">
            <div><span className="font-mono font-bold text-amber-300">SITUATION:</span> {pendingApproval.situation}</div>
            <div><span className="font-mono font-bold text-emerald-300">RECOMMENDED SOLUTION:</span> {pendingApproval.solution}</div>
            <div><span className="font-mono font-bold text-sky-300">REASON:</span> {pendingApproval.reason}</div>
          </div>
          <div className="flex items-center justify-between pt-1">
            <span className="font-mono font-bold text-white">{pendingApproval.prompt}</span>
            <div className="flex items-center space-x-2">
              <button
                onClick={handleApprove}
                className="px-3.5 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white font-mono font-bold transition"
              >
                ✅ Yes, Proceed
              </button>
              <button
                onClick={handleCancelApproval}
                className="px-3.5 py-1.5 rounded-xl bg-white/10 hover:bg-white/20 text-white font-mono font-bold transition"
              >
                ✖ Cancel
              </button>
            </div>
          </div>
        </div>
      )}

      {authStatusMsg && (
        <div className="px-4 py-2 rounded-xl bg-emerald-700 text-white text-xs font-mono font-bold text-center shadow-lg">
          {authStatusMsg}
        </div>
      )}

      {/* Expandable Agent Execution Trace Drawer */}
      {drawerOpen && lastResult && (
        <div className="glass-panel rounded-2xl p-4 border border-white/80 shadow-xl bg-white/95 backdrop-blur-md space-y-2.5 text-xs">
          <div className="flex items-center justify-between">
            <div className="flex items-center space-x-2 font-mono font-bold text-[#A51F52]">
              <Sparkles className="w-4 h-4" />
              <span>ATLAS-Q VOICE AGENT TRACE</span>
            </div>
            <button onClick={() => setDrawerOpen(false)} className="p-1 rounded-lg hover:bg-[#F4E3E6] text-[#735E60]">
              <X className="w-4 h-4" />
            </button>
          </div>

          {lastResult.error ? (
            <div className="text-red-700 font-mono">{lastResult.error}</div>
          ) : (
            <>
              <div className="text-[#28191D] font-medium whitespace-pre-line">{lastResult.answer || lastResult.reply || lastResult.message || lastResult.spoken_summary}</div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                {lastResult.agent_trace?.map((t) => (
                  <div key={t.step} className="p-2 rounded-xl bg-[#FDF9F8] border border-[#EBDCD8] space-y-0.5">
                    <div className="flex items-center justify-between font-mono text-[10px] font-bold text-[#28191D]">
                      <span>[{t.step}] {t.tool}</span>
                      <span className="text-[#735E60]">{t.latency_ms}ms</span>
                    </div>
                    <div className="text-[10px] text-[#735E60] truncate">{t.summary}</div>
                    <span className="inline-flex items-center space-x-1 text-[9px] font-mono font-bold text-emerald-700">
                      <CheckCircle2 className="w-3 h-3" />
                      <span>{t.provenance}</span>
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* Floating Voice Pill Bar */}
      <div className="rounded-full bg-[#28191D]/95 text-white px-3 py-2 shadow-2xl border border-white/15 backdrop-blur-md flex flex-col gap-1.5">
        <div className="flex items-center justify-between gap-2">
          <button
            onClick={toggleMic}
            disabled={processing}
            className={`inline-flex items-center space-x-1.5 px-3 py-1.5 rounded-full text-xs font-mono font-bold transition ${
              listening ? 'bg-red-500 text-white animate-pulse' : 'bg-[#A51F52] hover:bg-[#8e1945] text-white'
            }`}
          >
            {processing ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : listening ? <MicOff className="w-3.5 h-3.5" /> : <Mic className="w-3.5 h-3.5" />}
            <span>{processing ? 'Running...' : listening ? 'Listening' : 'ATLAS-Q Voice Agent'}</span>
          </button>

          <input
            type="text"
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && runCommand(transcript)}
            placeholder="Speak or type a command (e.g. Simulate 1.6x rain in Konaseema)..."
            className="flex-1 bg-transparent text-xs text-white placeholder-white/50 focus:outline-none px-2"
          />

          <button
            onClick={() => setTtsEnabled(!ttsEnabled)}
            title={ttsEnabled ? 'Voice output ON' : 'Voice output OFF'}
            className="p-1.5 rounded-full hover:bg-white/10 text-white/80"
          >
            {ttsEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
          </button>
        </div>

        {/* 3 Noise-Proof Voice Preset Chips */}
        <div className="flex flex-wrap items-center gap-1.5 px-1">
          {VOICE_PRESETS.map((preset, idx) => (
            <button
              key={idx}
              onClick={() => runCommand(preset)}
              disabled={processing}
              className="text-[10px] font-mono bg-white/10 hover:bg-white/20 text-white/90 px-2.5 py-0.5 rounded-full transition truncate max-w-[260px]"
            >
              🎙️ &lsquo;{preset}&rsquo;
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
