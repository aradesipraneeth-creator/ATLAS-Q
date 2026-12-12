import React, { useState, useRef } from 'react';
import {
  Mic,
  MicOff,
  Send,
  Volume2,
  VolumeX,
  X,
  CheckCircle2,
  AlertTriangle,
  ShieldCheck,
  Sparkles,
  Activity,
  Navigation,
  Minimize2,
  RotateCcw,
  MessageSquare,
  AudioWaveform,
  ShieldAlert,
  Radar
} from 'lucide-react';
import { sendVoiceCommand } from '../services/api';

export default function VoiceAgentBar({
  onExecuteActions = (actions) => {
    if (typeof window !== 'undefined' && typeof window.executeAtlasActions === 'function') {
      window.executeAtlasActions(actions);
    }
  },
  initialOpen = true
}) {
  const [isOpen, setIsOpen] = useState(initialOpen);
  const [mode, setMode] = useState('orb'); // 'orb' | 'chat'
  const [query, setQuery] = useState('');
  const [isListening, setIsListening] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [showBriefingDrawer, setShowBriefingDrawer] = useState(false);
  const [statusNote, setStatusNote] = useState('');
  const [authorizedId, setAuthorizedId] = useState(null);

  const [agentResponse, setAgentResponse] = useState({
    answer:
      '• SITUATION: Cyclone Remal watch active — ask any live question or issue a dispatch command.\n• WHAT TO DO (RECOMMENDED ACTION): Use the quick pills below or tap the orb to query live Open-Meteo, OpenWeatherMap, and 4-engine physics models.',
    spoken_summary:
      'Cyclone Remal watch active — ask any live question or issue a dispatch command.',
    agent_trace: [],
    ui_actions: [],
    pending_approval: null
  });

  const recognitionRef = useRef(null);

  const quickChips = [
    { label: 'Zoom AP Map', icon: Navigation, prompt: 'Zoom into Andhra Pradesh map and show high-risk river districts.' },
    { label: 'Kakinada 1.8x', icon: Activity, prompt: 'Simulate 1.8x rainfall and 2.4m surge in Kakinada and optimize shelters.' },
    { label: 'IMD Red Alert', icon: ShieldAlert, prompt: 'What is IMD Red Alert rainfall threshold?' },
    { label: 'Live Scan', icon: Radar, prompt: 'Run live Open-Meteo weather scan across Andhra Pradesh.' }
  ];

  const speakText = (text) => {
    if (isMuted || typeof window === 'undefined' || !('speechSynthesis' in window) || !text) return;
    try {
      window.speechSynthesis.cancel();
      const cleaned = text.replace(/[*#•`]/g, '').replace(/\s+/g, ' ').trim();
      const utterance = new SpeechSynthesisUtterance(cleaned.slice(0, 260));
      utterance.rate = 1.03;
      utterance.pitch = 1.0;
      utterance.onstart = () => setIsSpeaking(true);
      utterance.onend = () => setIsSpeaking(false);
      utterance.onerror = () => setIsSpeaking(false);
      window.speechSynthesis.speak(utterance);
    } catch {
      setIsSpeaking(false);
    }
  };

  const handleApproveAction = (approval) => {
    if (!approval) return;
    setAuthorizedId(approval.approval_id);
    if (Array.isArray(approval.ui_actions_on_confirm)) {
      onExecuteActions(approval.ui_actions_on_confirm);
    }
    const confirmMsg = 'Authorization confirmed. Executing dispatch protocol now.';
    setStatusNote('✔ Authorized by Officer — Protocol Executed');
    speakText(confirmMsg);
  };

  const submitCommand = async (rawText) => {
    const clean = (rawText || '').trim();
    if (!clean) {
      const msg = "Please be clear — I didn't catch that. Please repeat or type your question.";
      setStatusNote(msg);
      speakText(msg);
      return;
    }

    if (
      agentResponse?.pending_approval &&
      authorizedId !== agentResponse.pending_approval.approval_id &&
      /^(yes|proceed|yes,?\s*proceed|approve|confirm|go ahead)\b/i.test(clean)
    ) {
      handleApproveAction(agentResponse.pending_approval);
      setQuery('');
      return;
    }

    setStatusNote('');
    setIsLoading(true);
    setIsOpen(true);

    try {
      const data = await sendVoiceCommand(clean);
      const resolvedAnswer = data.answer || data.reply || data.message || '';
      const cleanSpoken = data.spoken_summary || resolvedAnswer.split('\n')[0];

      setAgentResponse({
        ...data,
        answer: resolvedAnswer,
        spoken_summary: cleanSpoken
      });
      setAuthorizedId(null);
      setQuery('');
      setShowBriefingDrawer(true);

      if (Array.isArray(data.ui_actions) && data.ui_actions.length > 0) {
        onExecuteActions(data.ui_actions);
      }
      speakText(cleanSpoken);
    } catch {
      setStatusNote('Please be clear and try again — reconnecting to ATLAS-Q sensors...');
    } finally {
      setIsLoading(false);
    }
  };

  const toggleMic = () => {
    if (isListening) {
      try {
        recognitionRef.current?.stop();
      } catch {}
      setIsListening(false);
      return;
    }

    const SpeechRecognition =
      typeof window !== 'undefined' && (window.SpeechRecognition || window.webkitSpeechRecognition);

    if (!SpeechRecognition) {
      setStatusNote('Microphone unavailable in this browser — switch to Chat mode to type.');
      setMode('chat');
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = 'en-IN';
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;
    recognitionRef.current = recognition;

    let capturedTranscript = '';

    recognition.onstart = () => {
      setIsListening(true);
      setStatusNote('Listening...');
    };

    recognition.onresult = (event) => {
      capturedTranscript = event.results?.[0]?.[0]?.transcript || '';
      setQuery(capturedTranscript);
    };

    recognition.onerror = (ev) => {
      setIsListening(false);
      if (ev?.error === 'no-speech' || ev?.error === 'aborted') {
        const msg = "Please be clear — I didn't catch that. Please repeat or type your question.";
        setStatusNote(msg);
        speakText(msg);
      }
    };

    recognition.onend = () => {
      setIsListening(false);
      if (capturedTranscript.trim()) {
        submitCommand(capturedTranscript);
      } else {
        setStatusNote("Please be clear — I didn't catch that. Please repeat or type your question.");
      }
    };

    try {
      recognition.start();
    } catch {
      setIsListening(false);
    }
  };

  const renderStructuredBrief = (text) => {
    if (!text) return null;
    const lines = text.split('\n').filter((l) => l.trim().length > 0);
    return (
      <div className="space-y-2 text-xs leading-relaxed text-[#24122B]">
        {lines.map((line, idx) => {
          const cleanLine = line.replace(/^[•\-*]\s*/, '');
          const match = cleanLine.match(
            /^(SITUATION|WHAT TO DO(?:\s*\(RECOMMENDED ACTION\))?|RECOMMENDED SOLUTION|REASON|CONFIRMATION):\s*(.*)$/i
          );
          if (match) {
            const label = match[1].toUpperCase();
            const body = match[2];
            const badgeStyle = label.startsWith('SITUATION')
              ? 'bg-[#FCE8F3] text-[#8C1D40] border-[#8C1D40]/20'
              : label.startsWith('WHAT') || label.startsWith('RECOMMENDED')
              ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
              : 'bg-amber-50 text-amber-800 border-amber-200';
            return (
              <div key={idx} className="space-y-0.5">
                <span
                  className={`inline-block px-1.5 py-0.5 rounded text-[9px] font-bold tracking-wider border ${badgeStyle}`}
                >
                  {label}
                </span>
                <p className="text-[#24122B]">{body}</p>
              </div>
            );
          }
          return (
            <p key={idx} className="font-semibold text-[#5E1A47]">
              {cleanLine}
            </p>
          );
        })}
      </div>
    );
  };

  return (
    <>
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@600;700;800&family=Space+Grotesk:wght@700;800&display=swap');
        @keyframes orbFloat {
          0%, 100% { transform: translateY(0px) scale(1) rotate(0deg); }
          50% { transform: translateY(-6px) scale(1.04) rotate(180deg); }
        }
        @keyframes orbPulseRing {
          0% { transform: scale(0.95); opacity: 0.7; }
          70% { transform: scale(1.38); opacity: 0; }
          100% { transform: scale(1.38); opacity: 0; }
        }
        .atlas-liquid-orb {
          background: conic-gradient(from 140deg at 38% 32%, #381E72 0deg, #6D28D9 95deg, #8C1D40 210deg, #EC4899 300deg, #381E72 360deg);
          box-shadow:
            inset -12px -14px 26px rgba(35, 4, 30, 0.72),
            inset 9px 10px 20px rgba(255, 255, 255, 0.85),
            0 20px 44px rgba(140, 29, 64, 0.32);
          animation: orbFloat 5.5s ease-in-out infinite;
        }
        .atlas-orb-ring {
          animation: orbPulseRing 1.9s cubic-bezier(0.24, 0, 0.38, 1) infinite;
        }
      `}</style>

      {/* Main Floating Glassmorphic Card */}
      {isOpen && (
        <div className="fixed bottom-6 right-24 z-50 w-[370px] sm:w-[395px] min-h-[470px] rounded-[30px] bg-white/95 backdrop-blur-2xl border border-[#8C1D40]/15 shadow-[0_28px_70px_-12px_rgba(92,16,64,0.28)] overflow-hidden flex flex-col font-['Plus_Jakarta_Sans']">
          {/* Top Header Bar */}
          <div className="flex items-center justify-between px-5 py-4 border-b border-slate-100/90">
            <div className="flex items-center gap-2.5">
              <button
                type="button"
                onClick={() => setIsOpen(false)}
                className="p-1.5 rounded-xl text-slate-700 hover:bg-slate-100 transition cursor-pointer"
                title="Collapse Assistant"
              >
                <Minimize2 className="w-4 h-4 stroke-[2.25]" />
              </button>
              <span className="font-['Space_Grotesk'] text-[15px] font-extrabold tracking-[0.12em] uppercase text-slate-950">
                ATLAS-Q AI
              </span>
            </div>

            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={() => {
                  if (!isMuted && typeof window !== 'undefined' && 'speechSynthesis' in window) {
                    window.speechSynthesis.cancel();
                    setIsSpeaking(false);
                  }
                  setIsMuted((m) => !m);
                }}
                className="p-1.5 rounded-full text-slate-700 hover:bg-slate-100 transition cursor-pointer"
                title={isMuted ? 'Unmute Voice' : 'Mute Voice'}
              >
                {isMuted ? <VolumeX className="w-4 h-4 text-rose-600" /> : <Volume2 className="w-4 h-4" />}
              </button>

              <button
                type="button"
                onClick={() => setShowBriefingDrawer((v) => !v)}
                className={`relative p-1.5 rounded-full transition cursor-pointer ${
                  showBriefingDrawer ? 'bg-[#8C1D40]/10 text-[#8C1D40]' : 'text-slate-700 hover:bg-slate-100'
                }`}
                title="Toggle Briefing Trace"
              >
                <Sparkles className="w-4 h-4" />
                {agentResponse?.agent_trace?.length > 0 && (
                  <span className="absolute top-1 right-1 w-1.5 h-1.5 rounded-full bg-[#8C1D40]" />
                )}
              </button>

              <button
                type="button"
                onClick={() => setShowBriefingDrawer(true)}
                className={`p-1.5 rounded-full transition cursor-pointer ${
                  agentResponse?.pending_approval ? 'text-amber-600 bg-amber-50' : 'text-slate-700 hover:bg-slate-100'
                }`}
                title="Officer Alert / Pending Approval"
              >
                <AlertTriangle className="w-4 h-4" />
              </button>
            </div>
          </div>

          {/* Center Body */}
          <div className="relative flex-1 flex flex-col justify-between bg-gradient-to-b from-white via-white to-[#F8F5FC]">
            {showBriefingDrawer || mode === 'chat' ? (
              <div className="p-4 overflow-y-auto max-h-[340px] space-y-3 flex-1">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-extrabold uppercase tracking-wider text-[#8C1D40] flex items-center gap-1">
                    <Activity className="w-3 h-3" /> Live ATLAS-Q Neural Core Briefing
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      setShowBriefingDrawer(false);
                      setMode('orb');
                    }}
                    className="text-[11px] font-bold text-[#6D28D9] hover:underline cursor-pointer"
                  >
                    Back to Orb
                  </button>
                </div>

                {renderStructuredBrief(agentResponse?.answer)}

                {agentResponse?.pending_approval && (
                  <div className="p-3 rounded-2xl bg-[#FDF4F8] border border-[#8C1D40]/25 space-y-2">
                    <div className="flex items-center gap-1.5 text-[11px] font-bold text-[#8C1D40]">
                      <ShieldCheck className="w-4 h-4 shrink-0" />
                      <span>{agentResponse.pending_approval.title}</span>
                    </div>
                    {authorizedId === agentResponse.pending_approval.approval_id ? (
                      <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-xl bg-emerald-600 text-white text-[11px] font-bold">
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>Authorized &amp; Executed</span>
                      </div>
                    ) : (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleApproveAction(agentResponse.pending_approval)}
                          className="px-3 py-1.5 rounded-xl bg-[#8C1D40] hover:bg-[#701532] text-white text-[11px] font-bold transition cursor-pointer"
                        >
                          ✅ Yes, Proceed
                        </button>
                        <button
                          type="button"
                          onClick={() => setAgentResponse((prev) => ({ ...prev, pending_approval: null }))}
                          className="px-2.5 py-1.5 rounded-xl bg-white text-slate-600 border border-slate-200 text-[11px] font-semibold hover:bg-slate-50 transition cursor-pointer"
                        >
                          ✖ Dismiss
                        </button>
                      </div>
                    )}
                  </div>
                )}

                {Array.isArray(agentResponse?.agent_trace) && agentResponse.agent_trace.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {agentResponse.agent_trace.map((t, i) => (
                      <span
                        key={i}
                        className="px-2 py-0.5 rounded-md bg-purple-50 border border-purple-200/70 text-[10px] font-semibold text-purple-900"
                      >
                        {t.tool}: {t.latency_ms}ms
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ) : (
              <div className="flex-1 flex flex-col items-center justify-center px-6 pt-5 pb-2 text-center">
                <div className="relative flex items-center justify-center my-2">
                  {(isListening || isSpeaking || isLoading) && (
                    <span className="atlas-orb-ring absolute w-36 h-36 rounded-full border-2 border-[#6D28D9]/70" />
                  )}
                  <button
                    type="button"
                    onClick={toggleMic}
                    title="Tap Orb to Speak"
                    className={`atlas-liquid-orb relative w-32 h-32 rounded-full cursor-pointer transition-transform hover:scale-105 focus:outline-none ${
                      isListening || isSpeaking ? 'scale-105' : ''
                    }`}
                  >
                    <span className="absolute top-3 left-5 w-10 h-4 rounded-full bg-white/55 blur-[1px] -rotate-25" />
                  </button>
                </div>

                <span className="mt-3 px-2.5 py-0.5 rounded-full text-[10px] font-extrabold tracking-widest uppercase bg-[#8C1D40]/10 text-[#8C1D40]">
                  {isListening ? 'LISTENING' : isSpeaking ? 'SPEAKING' : 'LIVE SENSORS'}
                </span>

                <p className="mt-2 text-[13px] font-extrabold tracking-tight text-slate-800 line-clamp-2 max-w-[300px]">
                  {statusNote
                    ? statusNote
                    : isLoading
                    ? 'Synthesizing live sensors & ATLAS-Q Neural Core...'
                    : agentResponse?.spoken_summary}
                </p>

                {/* Medium-Big Quick-Action Pills */}
                <div className="mt-4 flex flex-wrap justify-center gap-2 w-full">
                  {quickChips.map((chip, idx) => {
                    const Icon = chip.icon;
                    return (
                      <button
                        key={idx}
                        type="button"
                        onClick={() => submitCommand(chip.prompt)}
                        className="px-4 py-2.5 rounded-2xl text-[13px] font-extrabold bg-[#F8F5FC] hover:bg-[#8C1D40] text-slate-900 hover:text-white border border-[#8C1D40]/15 shadow-sm flex items-center gap-2 transition-all cursor-pointer"
                      >
                        <Icon className="w-4 h-4 shrink-0" />
                        <span>{chip.label}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* Inline Type-or-Speak Input Bar */}
            {mode === 'chat' && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  submitCommand(query);
                }}
                className="px-4 pb-2 pt-1.5 flex items-center gap-2"
              >
                <input
                  type="text"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Ask any live question..."
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-purple-200 text-xs font-semibold text-slate-900 placeholder:text-slate-400 focus:outline-none focus:border-[#8C1D40]"
                />
                <button
                  type="submit"
                  disabled={isLoading}
                  className="p-2.5 rounded-xl bg-[#8C1D40] text-white hover:bg-[#701532] disabled:opacity-50 shadow-sm cursor-pointer"
                >
                  <Send className="w-4 h-4 stroke-[2.25]" />
                </button>
              </form>
            )}

            {/* Bottom 3 Large 54px Circular Outline Buttons */}
            <div className="px-6 pb-5 pt-2 flex items-center justify-center gap-5">
              <button
                type="button"
                onClick={() => {
                  setStatusNote('');
                  setIsOpen(false);
                }}
                className="w-[54px] h-[54px] rounded-full bg-white hover:bg-purple-50 border-[1.5px] border-purple-300 text-purple-700 flex items-center justify-center shadow-sm transition hover:scale-105 cursor-pointer"
                title="Close / Clear"
              >
                <X className="w-5 h-5 stroke-[2]" />
              </button>

              <button
                type="button"
                onClick={() => submitCommand('Run live Open-Meteo weather scan across Andhra Pradesh.')}
                className="w-[54px] h-[54px] rounded-full bg-white hover:bg-purple-50 border-[1.5px] border-purple-300 text-purple-700 flex items-center justify-center shadow-sm transition hover:scale-105 cursor-pointer"
                title="Refresh Live Telemetry"
              >
                <RotateCcw className="w-5 h-5 stroke-[2]" />
              </button>

              <button
                type="button"
                onClick={toggleMic}
                className={`w-[54px] h-[54px] rounded-full border-[1.5px] flex items-center justify-center shadow-sm transition hover:scale-105 cursor-pointer ${
                  isListening
                    ? 'bg-[#8C1D40] border-[#8C1D40] text-white ring-4 ring-[#8C1D40]/25 animate-pulse'
                    : 'bg-white hover:bg-purple-50 border-purple-300 text-purple-700'
                }`}
                title={isListening ? 'Stop Listening' : 'Start Voice Input'}
              >
                {isListening ? <Mic className="w-5 h-5 stroke-[2]" /> : <MicOff className="w-5 h-5 stroke-[2]" />}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Right-Edge Vertical Dock */}
      <div className="fixed bottom-6 right-5 z-50 flex flex-col items-center gap-3">
        <button
          type="button"
          onClick={() => {
            setIsOpen(true);
            setMode('chat');
            setShowBriefingDrawer(true);
          }}
          className={`w-11 h-11 rounded-2xl flex items-center justify-center shadow-md border transition cursor-pointer ${
            isOpen && mode === 'chat'
              ? 'bg-[#381E72] text-white border-[#381E72]'
              : 'bg-white/95 hover:bg-white text-slate-700 border-[#8C1D40]/15'
          }`}
          title="Chat Input & Decision Briefing"
        >
          <MessageSquare className="w-5 h-5" />
        </button>

        <button
          type="button"
          onClick={() => {
            setIsOpen(true);
            setMode('orb');
            setShowBriefingDrawer(false);
          }}
          className={`w-11 h-11 rounded-2xl flex items-center justify-center shadow-md border transition cursor-pointer ${
            isOpen && mode === 'orb'
              ? 'bg-[#381E72] text-white border-[#381E72]'
              : 'bg-white/95 hover:bg-white text-slate-700 border-[#8C1D40]/15'
          }`}
          title="Voice Waveform Mode"
        >
          <AudioWaveform className="w-5 h-5" />
        </button>

        <button
          type="button"
          onClick={() => setIsOpen((prev) => !prev)}
          className="atlas-liquid-orb w-14 h-14 rounded-full flex items-center justify-center shadow-xl border-2 border-white/80 transition-transform hover:scale-105 cursor-pointer"
          title={isOpen ? 'Collapse ATLAS-Q AI' : 'Launch ATLAS-Q AI'}
        >
          <span className="w-4 h-3 rounded-xl bg-white/90 flex items-center justify-center gap-0.5">
            <span className="w-1 h-1 rounded-full bg-[#8C1D40]" />
            <span className="w-1 h-1 rounded-full bg-[#8C1D40]" />
          </span>
        </button>
      </div>
    </>
  );
}
