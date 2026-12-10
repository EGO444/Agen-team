import React, { useState } from 'react';
import { X, Puzzle, Plus, Trash2 } from 'lucide-react';
import { playMcClick, spawnPixelBurst } from './soundEngine.js';

export default function PluginsModal({
  open,
  onClose,
  plugins,
  onAddPlugin,
  onTogglePlugin,
  onDeletePlugin,
}) {
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [pluginType, setPluginType] = useState('prompt_skill');
  const [endpointOrCmd, setEndpointOrCmd] = useState('');

  if (!open) return null;

  const fx = (e) => {
    playMcClick();
    if (e?.clientX) spawnPixelBurst(e.clientX, e.clientY);
  };

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!name.trim() || !description.trim()) return;
    fx(e);
    await onAddPlugin({
      name: name.trim(),
      description: description.trim(),
      plugin_type: pluginType,
      endpoint_or_cmd: endpointOrCmd.trim(),
    });
    setName('');
    setDescription('');
    setEndpointOrCmd('');
  };

  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-xs flex items-center justify-center z-50 p-4">
      <div className="mc-panel bg-[#110D1C] border-[#2D214A] w-full max-w-xl overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#241A3D] flex items-center justify-between bg-[#0C0915] text-purple-300">
          <h2 className="text-xs font-pixel flex items-center gap-2">
            <Puzzle className="w-4 h-4" />
            PLUGINS · SHARED BY 4 AI
          </h2>
          <button
            onClick={(e) => {
              fx(e);
              onClose();
            }}
            className="mc-btn p-1 bg-rose-500/20 border-rose-500/40 text-rose-300 cursor-pointer"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="p-5 space-y-4 max-h-[72vh] overflow-y-auto text-xs">
          <div className="space-y-2">
            <div className="font-pixel text-[11px] text-purple-300/70">INSTALLED PLUGINS</div>
            {plugins.map((pl) => (
              <div
                key={pl.id}
                className="mc-panel bg-[#19122B] p-3 flex items-center justify-between gap-3"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-bold text-slate-100">{pl.name}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded border border-purple-500/30 bg-purple-500/15 text-purple-300 font-bold">
                      {pl.plugin_type}
                    </span>
                  </div>
                  <div className="text-slate-400 mt-0.5">{pl.description}</div>
                  {pl.endpoint_or_cmd && (
                    <div className="text-[11px] font-mono text-slate-500 truncate mt-0.5">
                      {pl.endpoint_or_cmd}
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    onClick={(e) => {
                      fx(e);
                      onTogglePlugin(pl.id, !pl.enabled);
                    }}
                    className={`mc-btn px-2.5 py-1 text-[10px] font-pixel cursor-pointer ${
                      pl.enabled
                        ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-300'
                        : 'bg-[#09070F] text-slate-500'
                    }`}
                  >
                    {pl.enabled ? 'ON' : 'OFF'}
                  </button>
                  <button
                    onClick={(e) => {
                      fx(e);
                      onDeletePlugin(pl.id);
                    }}
                    className="mc-btn p-1.5 bg-rose-500/15 border-rose-500/30 text-rose-300 cursor-pointer"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            ))}
          </div>

          <form onSubmit={handleAdd} className="mc-panel bg-[#19122B] p-3.5 space-y-2.5">
            <div className="font-pixel text-[11px] text-purple-300">+ ADD NEW PLUGIN</div>
            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="ชื่อปลั๊กอิน (เช่น notion_sync)"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className="mc-inset px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none"
              />
              <select
                value={pluginType}
                onChange={(e) => setPluginType(e.target.value)}
                className="mc-inset px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none font-bold"
              >
                <option value="prompt_skill">Prompt Skill / กติกาพิเศษ</option>
                <option value="webhook">API / Webhook URL</option>
                <option value="command">Local Tool / Command</option>
              </select>
            </div>
            <input
              type="text"
              placeholder="คำอธิบายหน้าที่ (เพื่อให้ GPT/Claude/Gemini รู้ว่าใช้ทำอะไร)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="mc-inset w-full px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none"
            />
            <input
              type="text"
              placeholder="URL / คำสั่ง / รายละเอียดเพิ่มเติม (ถ้ามี)"
              value={endpointOrCmd}
              onChange={(e) => setEndpointOrCmd(e.target.value)}
              className="mc-inset w-full px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none"
            />
            <button
              type="submit"
              className="mc-btn flex items-center gap-1.5 px-4 py-1.5 bg-purple-600/30 border-purple-500/50 text-purple-200 text-[11px] font-pixel cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              ADD PLUGIN
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
