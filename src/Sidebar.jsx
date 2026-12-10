import React, { useState } from 'react';
import { Plus, Settings, Pencil, Trash2, Check, X, RotateCcw, Pickaxe, Puzzle } from 'lucide-react';
import { playMcClick, spawnPixelBurst } from './soundEngine.js';

export const AGENT_THEME = {
  claude: {
    dot: 'bg-orange-400',
    badge: 'bg-orange-500/15 text-orange-300 border-orange-500/35',
    icon: 'text-orange-400',
  },
  gpt: {
    dot: 'bg-emerald-400',
    badge: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/35',
    icon: 'text-emerald-400',
  },
  studio: {
    dot: 'bg-sky-400',
    badge: 'bg-sky-500/15 text-sky-300 border-sky-500/35',
    icon: 'text-sky-400',
  },
  gemini: {
    dot: 'bg-violet-400',
    badge: 'bg-violet-500/15 text-violet-300 border-violet-500/35',
    icon: 'text-violet-400',
  },
};

export default function Sidebar({
  projects,
  activeProjectId,
  onSelectProject,
  onNewProject,
  onRenameProject,
  onDeleteProject,
  agents,
  demoMode,
  onSimulateLimit,
  onResetAgent,
  onOpenPlugins,
  onOpenSettings,
  backendOnline,
  pluginsCount = 0,
}) {
  const [editingId, setEditingId] = useState(null);
  const [editTitle, setEditTitle] = useState('');

  const fx = (e) => {
    playMcClick();
    if (e?.clientX) spawnPixelBurst(e.clientX, e.clientY);
  };

  const startEdit = (e, p) => {
    e.stopPropagation();
    fx(e);
    setEditingId(p.id);
    setEditTitle(p.title);
  };

  const commitEdit = async (e, id) => {
    e?.stopPropagation();
    fx(e);
    if (editTitle.trim()) {
      await onRenameProject(id, editTitle.trim());
    }
    setEditingId(null);
  };

  return (
    <aside className="agen-sidebar fixed inset-y-0 left-0 z-40 md:static w-72 md:w-68 bg-[#100C1C] border-r border-[#241A3D] flex flex-col justify-between pt-4 md:pt-11 pb-3 px-3 shrink-0 shadow-2xl md:shadow-none">
      <div className="overflow-y-auto pr-0.5">
        <button
          onClick={(e) => {
            fx(e);
            onNewProject();
          }}
          className="mc-btn w-full flex items-center justify-center gap-2 px-3 py-2.5 bg-purple-600/25 hover:bg-purple-600/35 border-purple-500/45 text-purple-200 text-xs font-pixel tracking-wide cursor-pointer"
        >
          <Plus className="w-4 h-4" />
          NEW WORKSPACE
        </button>

        <div className="mt-5 px-1 text-[10px] font-pixel text-purple-300/60 uppercase tracking-widest">
          WORKSPACES
        </div>
        <div className="mt-2 space-y-1.5">
          {projects.map((p) => {
            const isActive = p.id === activeProjectId;
            if (editingId === p.id) {
              return (
                <div
                  key={p.id}
                  className="mc-inset flex items-center gap-1 px-2.5 py-1.5 bg-[#09070F]"
                >
                  <input
                    autoFocus
                    value={editTitle}
                    onChange={(e) => setEditTitle(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === 'Enter') commitEdit(e, p.id);
                      if (e.key === 'Escape') setEditingId(null);
                    }}
                    className="flex-1 text-xs outline-none bg-transparent min-w-0 font-medium text-slate-100"
                  />
                  <button
                    onClick={(e) => commitEdit(e, p.id)}
                    className="p-0.5 text-emerald-400 hover:bg-emerald-500/20 rounded cursor-pointer"
                  >
                    <Check className="w-3.5 h-3.5" />
                  </button>
                  <button
                    onClick={() => setEditingId(null)}
                    className="p-0.5 text-slate-400 hover:bg-slate-800 rounded cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
              );
            }

            return (
              <div
                key={p.id}
                onClick={(e) => {
                  fx(e);
                  onSelectProject(p.id);
                }}
                className={`group flex items-center justify-between px-3 py-2 rounded-lg text-xs font-medium transition cursor-pointer ${
                  isActive
                    ? 'bg-purple-500/20 border border-purple-500/45 text-purple-100'
                    : 'bg-[#171126]/70 border border-transparent hover:border-[#2D214A] text-slate-400 hover:text-purple-100'
                }`}
              >
                <span className="truncate flex-1">{p.title}</span>
                <div className="hidden group-hover:flex items-center gap-1 ml-1 shrink-0">
                  <button
                    onClick={(e) => startEdit(e, p)}
                    title="เปลี่ยนชื่อ"
                    className="p-1 rounded bg-[#211836] text-slate-300 hover:text-amber-300 cursor-pointer"
                  >
                    <Pencil className="w-3 h-3" />
                  </button>
                  {projects.length > 1 && (
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        fx(e);
                        onDeleteProject(p.id);
                      }}
                      title="ลบโปรเจกต์"
                      className="p-1 rounded bg-[#211836] text-rose-400 hover:bg-rose-500/20 cursor-pointer"
                    >
                      <Trash2 className="w-3 h-3" />
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      <div className="space-y-2 pt-2">
        <div className="mc-panel agen-card bg-[#171126] p-3">
          <div className="flex items-center justify-between mb-2.5">
            <div className="flex items-center gap-1.5">
              <Pickaxe className="w-3.5 h-3.5 text-purple-400" />
              <span className="text-[11px] font-pixel text-purple-100">AGENTS (4 AI)</span>
            </div>
            <span
              className={`text-[10px] px-2 py-0.5 rounded border font-bold ${
                demoMode
                  ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                  : 'bg-emerald-500/15 border-emerald-500/40 text-emerald-300'
              }`}
            >
              {demoMode ? 'DEMO' : 'LIVE'}
            </span>
          </div>

          <div className="space-y-2.5">
            {agents.map((ag) => {
              const theme = AGENT_THEME[ag.id] || AGENT_THEME.claude;
              const progressPct = ag.status === 'COOLDOWN' ? Math.min(100, (ag.cooldown / 25) * 100) : 0;
              return (
                <div key={ag.id} className="space-y-1 group">
                  <div className="flex items-center justify-between text-xs">
                    <div className="flex items-center gap-2">
                      <span
                        className={`w-2.5 h-2.5 rounded-full ${
                          ag.status === 'WORKING'
                            ? `${theme.dot} animate-ping`
                            : ag.status === 'READY'
                            ? theme.dot
                            : 'bg-amber-400'
                        }`}
                      />
                      <span className="font-semibold text-slate-200">{ag.name}</span>
                    </div>
                    <div className="flex items-center gap-1">
                      {ag.status === 'READY' && (
                        <button
                          onClick={(e) => {
                            fx(e);
                            onSimulateLimit(ag.id);
                          }}
                          title="จำลองติดลิมิต 429"
                          className="hidden group-hover:inline text-[10px] px-1.5 py-0.5 rounded border border-rose-500/40 bg-rose-500/15 text-rose-300 font-bold cursor-pointer"
                        >
                          429
                        </button>
                      )}
                      {ag.status === 'COOLDOWN' && (
                        <button
                          onClick={(e) => {
                            fx(e);
                            onResetAgent(ag.id);
                          }}
                          title="รีเซ็ตให้พร้อมทันที"
                          className="hidden group-hover:inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded border border-emerald-500/40 bg-emerald-500/15 text-emerald-300 font-bold cursor-pointer"
                        >
                          <RotateCcw className="w-2.5 h-2.5" />
                        </button>
                      )}
                      <span
                        className={`font-pixel text-[10px] ${
                          ag.status === 'WORKING'
                            ? 'text-sky-400'
                            : ag.status === 'READY'
                            ? 'text-emerald-400'
                            : 'text-amber-400'
                        }`}
                      >
                        {ag.status === 'WORKING' && 'ACTIVE'}
                        {ag.status === 'READY' && 'READY'}
                        {ag.status === 'COOLDOWN' && `${ag.cooldown}s`}
                      </span>
                    </div>
                  </div>
                  {ag.status === 'COOLDOWN' && (
                    <div className="w-full h-1.5 bg-slate-800 rounded-full overflow-hidden">
                      <div
                        className="h-full bg-amber-400 transition-all duration-700"
                        style={{ width: `${progressPct}%` }}
                      />
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        <div className="grid grid-cols-2 gap-1.5">
          <button
            onClick={(e) => {
              fx(e);
              onOpenPlugins();
            }}
            className="mc-btn agen-card flex items-center justify-center gap-1.5 px-2 py-2 bg-[#171126] text-[10px] font-pixel text-purple-300 cursor-pointer"
          >
            <Puzzle className="w-3.5 h-3.5" />
            PLUGINS ({pluginsCount})
          </button>
          <button
            onClick={(e) => {
              fx(e);
              onOpenSettings();
            }}
            className="mc-btn agen-card flex items-center justify-between px-2.5 py-2 bg-[#171126] text-[10px] font-pixel text-slate-300 cursor-pointer"
          >
            <span className="flex items-center gap-1">
              <Settings className="w-3.5 h-3.5" />
              KEYS
            </span>
            <span
              className={`w-2 h-2 rounded-full ${
                backendOnline ? 'bg-emerald-400 shadow-[0_0_6px_#34d399]' : 'bg-rose-500'
              }`}
            />
          </button>
        </div>
      </div>
    </aside>
  );
}
