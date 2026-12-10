import React from 'react';
import { Copy, Check, CheckCircle2, Circle } from 'lucide-react';
import { playMcClick, spawnPixelBurst } from './soundEngine.js';

export default function RightDrawer({
  drawerTab,
  setDrawerTab,
  sharedState,
  copied,
  onCopy,
}) {
  const fx = (e) => {
    playMcClick();
    if (e?.clientX) spawnPixelBurst(e.clientX, e.clientY);
  };

  return (
    <aside className="agen-sidebar fixed inset-y-0 right-0 z-40 md:static w-80 sm:w-92 bg-[#100C1C] border-l border-[#241A3D] flex flex-col shrink-0 shadow-2xl md:shadow-none">
      <div className="agen-header h-13 border-b border-[#241A3D] px-3 flex items-center gap-2 bg-[#0C0915]">
        <button
          onClick={(e) => {
            fx(e);
            setDrawerTab('artifact');
          }}
          className={`mc-btn px-3 py-1 text-[11px] font-pixel cursor-pointer ${
            drawerTab === 'artifact'
              ? 'bg-purple-500/25 border-purple-500/45 text-purple-200'
              : 'bg-[#171126] text-slate-400'
          }`}
        >
          ARTIFACT
        </button>
        <button
          onClick={(e) => {
            fx(e);
            setDrawerTab('state');
          }}
          className={`mc-btn px-3 py-1 text-[11px] font-pixel cursor-pointer ${
            drawerTab === 'state'
              ? 'bg-fuchsia-500/20 border-fuchsia-500/40 text-fuchsia-300'
              : 'bg-[#171126] text-slate-400'
          }`}
        >
          SHARED STATE
        </button>
      </div>

      {drawerTab === 'artifact' ? (
        <div className="flex-1 flex flex-col p-3 overflow-hidden">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs font-mono font-semibold text-purple-200">
              {sharedState.artifact_title || 'output.py'}
            </span>
            <button
              onClick={(e) => {
                fx(e);
                onCopy();
              }}
              className="mc-btn flex items-center gap-1 text-[11px] font-pixel px-2.5 py-1 bg-[#171126] text-slate-200 cursor-pointer"
            >
              {copied ? (
                <Check className="w-3.5 h-3.5 text-emerald-400" />
              ) : (
                <Copy className="w-3.5 h-3.5" />
              )}
              {copied ? 'COPIED' : 'COPY'}
            </button>
          </div>
          <pre className="mc-inset agen-inset-bg flex-1 bg-[#08060E] text-purple-200 p-3.5 text-xs font-mono overflow-auto leading-relaxed select-text">
            {sharedState.artifact_code || '# ยังไม่มีโค้ดหรือ Artifact ในงานนี้'}
          </pre>
        </div>
      ) : (
        <div className="flex-1 p-4 space-y-4 overflow-y-auto text-xs select-text">
          <div>
            <div className="font-pixel text-[11px] text-purple-300/70 mb-2">OBJECTIVE CHECKLIST</div>
            <div className="mc-panel space-y-2 bg-[#171126] p-3">
              {(sharedState.checklist || []).length === 0 && (
                <div className="text-slate-500">ยังไม่มีรายการงานย่อย</div>
              )}
              {(sharedState.checklist || []).map((item, idx) => (
                <div key={idx} className="flex items-center gap-2 text-slate-200 font-medium">
                  {item.status === 'done' ? (
                    <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
                  ) : (
                    <Circle className="w-4 h-4 text-slate-600 shrink-0" />
                  )}
                  <span>{item.text}</span>
                </div>
              ))}
            </div>
          </div>

          <div>
            <div className="font-pixel text-[11px] text-purple-300/70 mb-2">HANDOFF MEMORY</div>
            <div className="mc-panel bg-[#171126] border-purple-500/30 p-3.5 leading-relaxed text-slate-200 font-medium">
              {sharedState.handoff_summary || 'ยังไม่มีข้อมูลส่งต่อ'}
            </div>
          </div>
        </div>
      )}
    </aside>
  );
}
