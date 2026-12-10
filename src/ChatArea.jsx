import React, { useRef, useState, useEffect } from 'react';
import {
  Send,
  Zap,
  Sparkles,
  Paperclip,
  X,
  Code2,
  Layers,
  Search,
  Mic,
  MicOff,
  Maximize2,
  Copy,
  Check,
} from 'lucide-react';
import { AGENT_THEME } from './Sidebar.jsx';
import MarkdownMessage from './MarkdownMessage.jsx';
import { playMcClick, playXpPickup, spawnPixelBurst } from './soundEngine.js';

const STARTER_CARDS = [
  {
    icon: Code2,
    color: 'bg-orange-500/15 text-orange-400 border-orange-500/30',
    title: 'ARCHITECTURE & CODE',
    prompt: 'ช่วยวางโครงสร้างและเขียนโค้ด FastAPI สำหรับระบบจัดการออเดอร์ให้หน่อย',
  },
  {
    icon: Layers,
    color: 'bg-emerald-500/15 text-emerald-400 border-emerald-500/30',
    title: 'SYSTEM BLUEPRINT',
    prompt: 'ช่วยวางแผนพัฒนาเว็บขายสินค้าออนไลน์ แบ่งเป็นเฟสพร้อมโครงสร้าง JSON',
  },
  {
    icon: Search,
    color: 'bg-sky-500/15 text-sky-400 border-sky-500/30',
    title: 'AUDIT & OPTIMIZE',
    prompt: 'ช่วยตรวจสอบจุดอ่อนและแนะนำการปรับปรุงประสิทธิภาพของโค้ดชุดนี้ให้หน่อย',
  },
];

export default function ChatArea({
  messages,
  chatEndRef,
  input,
  setInput,
  selectedMode,
  setSelectedMode,
  onSend,
  backendOnline,
  workingAgent,
}) {
  const fileInputRef = useRef(null);
  const [attachedFile, setAttachedFile] = useState(null);
  const [listening, setListening] = useState(false);
  const [focusedMsg, setFocusedMsg] = useState(null);
  const [copiedPopup, setCopiedPopup] = useState(false);

  useEffect(() => {
    if (!focusedMsg) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape') setFocusedMsg(null);
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [focusedMsg]);

  const handleCopyPopup = () => {
    if (!focusedMsg?.content) return;
    navigator.clipboard.writeText(focusedMsg.content);
    setCopiedPopup(true);
    setTimeout(() => setCopiedPopup(false), 1800);
  };

  const toggleVoice = () => {
    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRec) return;
    if (listening) {
      setListening(false);
      return;
    }
    const rec = new SpeechRec();
    rec.lang = 'th-TH';
    rec.interimResults = false;
    rec.onstart = () => setListening(true);
    rec.onend = () => setListening(false);
    rec.onerror = () => setListening(false);
    rec.onresult = (ev) => {
      const text = ev.results?.[0]?.[0]?.transcript || '';
      if (text) setInput((prev) => (prev ? `${prev} ${text}` : text));
    };
    rec.start();
  };

  const handleFileChange = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    if (file.type.startsWith('image/')) {
      reader.onload = () => {
        setAttachedFile({
          name: file.name,
          isImage: true,
          preview: String(reader.result || ''),
          content: `[IMAGE_DATA_URL:${String(reader.result || '')}]`,
        });
      };
      reader.readAsDataURL(file);
    } else {
      reader.onload = () => {
        setAttachedFile({ name: file.name, content: String(reader.result || '').slice(0, 12000) });
      };
      reader.readAsText(file);
    }
    e.target.value = '';
  };

  const triggerSend = (e, overrideText = null) => {
    const baseText = overrideText !== null ? overrideText : input;
    if (!baseText.trim() && !attachedFile) return;

    playXpPickup();
    if (e?.clientX) spawnPixelBurst(e.clientX, e.clientY);

    const fullPrompt = attachedFile
      ? `${baseText.trim()}\n\n[ไฟล์แนบ: ${attachedFile.name}]\n\`\`\`\n${attachedFile.content}\n\`\`\``
      : baseText.trim();

    setAttachedFile(null);
    onSend(fullPrompt);
  };

  return (
    <>
      <div className="agen-main flex-1 overflow-y-auto px-3 sm:px-6 py-4 sm:py-6 select-text bg-[#09070F]">
        <div className="max-w-2xl mx-auto space-y-5">
          {messages.length === 0 && (
            <div className="py-8 sm:py-10 space-y-6">
              <div className="text-center space-y-2.5">
                <div className="inline-flex items-center gap-2 px-3.5 py-1.5 bg-purple-500/15 border border-purple-500/35 rounded-full text-xs font-pixel text-purple-300">
                  <Sparkles className="w-3.5 h-3.5 text-purple-400" />
                  VIOLET COMMAND · 4-AI TEAM
                </div>
                <h2 className="text-lg sm:text-xl font-bold text-purple-50">
                  วันนี้ให้ทีม AI ช่วยวิเคราะห์และสร้างงานอะไรดีครับ?
                </h2>
                <p className="text-xs text-slate-400">
                  ระบบจะเลือก AI ที่เหมาะที่สุดเริ่มงานให้ และส่งไม้ต่ออัตโนมัติทันทีเมื่อติดลิมิต
                </p>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {STARTER_CARDS.map((card, i) => {
                  const Icon = card.icon;
                  return (
                    <button
                      key={i}
                      onClick={(e) => triggerSend(e, card.prompt)}
                      className="mc-btn text-left p-3.5 bg-[#151024] hover:bg-[#1D1533] space-y-2 cursor-pointer"
                    >
                      <div className={`w-8 h-8 rounded-md border flex items-center justify-center ${card.color}`}>
                        <Icon className="w-4 h-4" />
                      </div>
                      <div className="text-[11px] font-pixel text-purple-100">{card.title}</div>
                      <div className="text-[11px] text-slate-400 line-clamp-2">{card.prompt}</div>
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {messages.map((msg) => {
            if (msg.type === 'user') {
              return (
                <div key={msg.id} className="flex justify-end">
                  <div className="mc-panel agen-user-bubble bg-[#2D1B54] border-purple-500/45 text-purple-50 font-medium px-4 py-3 max-w-[88%] sm:max-w-[82%] text-sm leading-relaxed whitespace-pre-wrap">
                    {msg.content}
                  </div>
                </div>
              );
            }
            if (msg.type === 'handoff') {
              return (
                <div key={msg.id} className="flex items-center justify-center my-2">
                  <div className="mc-panel flex items-center gap-2 px-4 py-1.5 bg-fuchsia-500/10 border-fuchsia-500/30 text-xs text-fuchsia-300 font-semibold">
                    <Zap className="w-3.5 h-3.5 text-fuchsia-400 shrink-0" />
                    <span>{msg.content}</span>
                  </div>
                </div>
              );
            }
            const theme = AGENT_THEME[msg.agent_id] || AGENT_THEME.claude;
            return (
              <div key={msg.id} className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <span
                    className={`inline-flex items-center gap-1.5 text-[11px] font-pixel px-2.5 py-0.5 rounded border ${theme.badge}`}
                  >
                    <Sparkles className={`w-3 h-3 ${theme.icon}`} />
                    {msg.agent_name || 'AI'}
                  </span>
                </div>
                <div
                  onClick={() => {
                    playMcClick();
                    setFocusedMsg(msg);
                  }}
                  title="คลิกเพื่อเปิดอ่านกลางจอ"
                  className="mc-panel agen-card-alt bg-[#151024] hover:border-purple-500/55 transition-colors p-4 cursor-pointer group"
                >
                  <div className="flex items-center justify-end gap-1 text-[10px] font-pixel text-purple-400 opacity-0 group-hover:opacity-100 transition-opacity mb-1">
                    <Maximize2 className="w-3 h-3" />
                    <span>คลิกเพื่ออ่านกลางจอ</span>
                  </div>
                  <MarkdownMessage content={msg.content} />
                </div>
              </div>
            );
          })}

          {workingAgent && (
            <div className="mc-panel bg-[#151024] p-3.5 max-w-xs space-y-2">
              <div className="flex items-center justify-between text-xs font-pixel text-purple-100">
                <span>{workingAgent.name} PROCESSING...</span>
                <div className="flex gap-1">
                  <span className="w-2 h-2 rounded-full bg-purple-400 animate-bounce" />
                  <span className="w-2 h-2 rounded-full bg-fuchsia-400 animate-bounce [animation-delay:120ms]" />
                  <span className="w-2 h-2 rounded-full bg-violet-400 animate-bounce [animation-delay:240ms]" />
                </div>
              </div>
              <div className="w-full h-2 bg-[#1F1735] border border-[#2D214A] rounded-full overflow-hidden">
                <div className="h-full w-full mc-xp-bar" />
              </div>
            </div>
          )}

          <div ref={chatEndRef} />
        </div>
      </div>

      <div className="agen-main px-3 sm:px-6 pb-4 sm:pb-5 pt-2 bg-[#09070F]">
        <div className="max-w-2xl mx-auto mc-panel agen-panel-bg bg-[#110D1C] p-3">
          {attachedFile && (
            <div className="mb-2 inline-flex items-center gap-2 px-2.5 py-1 bg-purple-500/15 border border-purple-500/35 rounded text-xs text-purple-300 font-semibold">
              {attachedFile.isImage && attachedFile.preview ? (
                <img src={attachedFile.preview} alt="preview" className="w-5 h-5 rounded object-cover" />
              ) : (
                <Paperclip className="w-3 h-3" />
              )}
              <span className="truncate max-w-48">{attachedFile.name}</span>
              <button
                onClick={() => {
                  playMcClick();
                  setAttachedFile(null);
                }}
                className="hover:text-rose-400 cursor-pointer"
              >
                <X className="w-3 h-3" />
              </button>
            </div>
          )}

          <textarea
            rows={2}
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                triggerSend(e);
              }
            }}
            placeholder="สั่งงานทีม AI 4 ตัว (Shift+Enter ขึ้นบรรทัดใหม่, Enter เพื่อส่ง)..."
            className="w-full resize-none outline-none text-sm bg-transparent text-slate-100 placeholder:text-slate-500 font-medium"
          />

          <div className="flex flex-wrap items-center justify-between gap-2 mt-2 pt-2 border-t border-[#241A3D]">
            <div className="flex items-center gap-1.5 sm:gap-2">
              <input
                ref={fileInputRef}
                type="file"
                accept=".txt,.md,.py,.js,.jsx,.ts,.tsx,.json,.csv,.html,.css,.png,.jpg,.jpeg,.webp"
                onChange={handleFileChange}
                className="hidden"
              />
              <button
                onClick={(e) => {
                  playMcClick();
                  spawnPixelBurst(e.clientX, e.clientY);
                  fileInputRef.current?.click();
                }}
                title="แนบไฟล์โค้ด ข้อความ หรือรูปภาพ"
                className="mc-btn p-1.5 bg-[#19122B] text-slate-300 hover:text-white cursor-pointer"
              >
                <Paperclip className="w-4 h-4" />
              </button>

              <button
                onClick={() => {
                  playMcClick();
                  toggleVoice();
                }}
                title="สั่งงานด้วยเสียง (Voice Input)"
                className={`mc-btn p-1.5 cursor-pointer ${
                  listening
                    ? 'bg-rose-500/20 text-rose-400 border-rose-500/40'
                    : 'bg-[#19122B] text-slate-300 hover:text-white'
                }`}
              >
                {listening ? <MicOff className="w-4 h-4 animate-pulse" /> : <Mic className="w-4 h-4" />}
              </button>

              <select
                value={selectedMode}
                onChange={(e) => {
                  playMcClick();
                  setSelectedMode(e.target.value);
                }}
                className="mc-inset text-[11px] sm:text-xs bg-[#09070F] px-2 sm:px-2.5 py-1.5 text-purple-100 font-semibold outline-none cursor-pointer"
              >
                <option value="auto">AUTO ROUTER (4 AI)</option>
                <option value="meeting_room">MEETING ROOM (ห้องประชุม 4 AI)</option>
                <option value="team_review">TEAM REVIEW (2-STEP)</option>
                <option value="claude">START: CLAUDE</option>
                <option value="gpt">START: GPT</option>
                <option value="studio">START: AI STUDIO</option>
                <option value="gemini">START: GEMINI</option>
              </select>
            </div>

            <button
              onClick={(e) => triggerSend(e)}
              disabled={!backendOnline}
              className="mc-btn agen-accent-btn flex items-center gap-1.5 px-3.5 sm:px-4 py-1.5 bg-purple-600 hover:bg-purple-500 disabled:opacity-40 text-white text-xs font-pixel cursor-pointer"
            >
              <Send className="w-3.5 h-3.5" />
              EXECUTE
            </button>
          </div>
        </div>
      </div>

      {focusedMsg && (
        <div
          onClick={() => setFocusedMsg(null)}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-3 sm:p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="mc-panel w-full max-w-3xl max-h-[85vh] bg-[#110D1C] border-[#2D214A] flex flex-col shadow-2xl"
          >
            <div className="flex items-center justify-between px-4 sm:px-5 py-3.5 bg-[#0C0915] border-b border-[#241A3D]">
              <div className="flex items-center gap-2.5">
                {(() => {
                  const theme = AGENT_THEME[focusedMsg.agent_id] || AGENT_THEME.claude;
                  return (
                    <span className={`inline-flex items-center gap-1.5 text-xs font-pixel px-2.5 py-1 rounded border ${theme.badge}`}>
                      <Sparkles className={`w-3.5 h-3.5 ${theme.icon}`} />
                      {focusedMsg.agent_name || 'AI'}
                    </span>
                  );
                })()}
                <span className="hidden sm:inline text-[11px] text-slate-400 font-pixel">FOCUS READER · ESC เพื่อปิด</span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() => {
                    playMcClick();
                    handleCopyPopup();
                  }}
                  className="mc-btn flex items-center gap-1.5 px-3 py-1 bg-[#19122B] text-slate-200 hover:text-white text-[11px] font-pixel cursor-pointer"
                >
                  {copiedPopup ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  {copiedPopup ? 'COPIED' : 'COPY'}
                </button>
                <button
                  onClick={() => {
                    playMcClick();
                    setFocusedMsg(null);
                  }}
                  className="mc-btn p-1.5 bg-rose-500/20 text-rose-400 hover:bg-rose-500/30 cursor-pointer"
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
            </div>
            <div className="p-4 sm:p-6 overflow-y-auto select-text flex-1">
              <MarkdownMessage content={focusedMsg.content} large />
            </div>
          </div>
        </div>
      )}
    </>
  );
}
