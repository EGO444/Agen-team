import React, { useState } from 'react';
import { X } from 'lucide-react';
import { playMcClick, spawnPixelBurst } from './soundEngine.js';
import { testAgentApi } from './api.js';

export default function SettingsModal({
  open,
  onClose,
  form,
  setForm,
  onSave,
  saving,
}) {
  const [testResults, setTestResults] = useState({});
  const [testingId, setTestingId] = useState(null);

  if (!open) return null;

  const fx = (e) => {
    playMcClick();
    if (e?.clientX) spawnPixelBurst(e.clientX, e.clientY);
  };

  const handleTest = async (e, agId) => {
    fx(e);
    setTestingId(agId);
    await onSave(true);
    const res = await testAgentApi(agId);
    setTestResults((prev) => ({ ...prev, [agId]: res }));
    setTestingId(null);
  };

  return (
    <div className="fixed inset-0 bg-black/80 backdrop-blur-xs flex items-center justify-center z-50 p-4">
      <div className="mc-panel bg-[#110D1C] border-[#2D214A] w-full max-w-lg overflow-hidden">
        <div className="px-5 py-3.5 border-b border-[#241A3D] flex items-center justify-between bg-[#0C0915] text-purple-300">
          <h2 className="text-xs font-pixel">SETTINGS · 4-AI API KEYS</h2>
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

        <div className="p-5 space-y-4 max-h-[70vh] overflow-y-auto text-xs">
          <label className="mc-panel flex items-center justify-between p-3 bg-fuchsia-500/10 border-fuchsia-500/30 cursor-pointer">
            <div>
              <div className="font-bold text-fuchsia-300">โหมดจำลอง (Demo Mode)</div>
              <div className="text-fuchsia-200/70">
                ทดสอบส่งไม้ต่อและติดลิมิต 429 ได้ทันทีโดยไม่ต้องใช้ API Key จริง
              </div>
            </div>
            <input
              type="checkbox"
              checked={form.demo_mode}
              onChange={(e) => {
                playMcClick();
                setForm((prev) => ({ ...prev, demo_mode: e.target.checked }));
              }}
              className="w-4 h-4 accent-purple-500"
            />
          </label>

          {form.agents.map((ag, idx) => {
            const tr = testResults[ag.id];
            return (
              <div key={ag.id} className="mc-panel bg-[#19122B] p-3 space-y-2">
                <div className="flex items-center justify-between">
                  <div className="font-bold text-slate-200">{ag.name} ({ag.role})</div>
                  <button
                    type="button"
                    onClick={(e) => handleTest(e, ag.id)}
                    disabled={testingId === ag.id}
                    className="mc-btn px-2.5 py-0.5 bg-purple-500/20 border-purple-500/40 text-purple-300 text-[10px] font-pixel cursor-pointer"
                  >
                    {testingId === ag.id ? '...' : 'TEST'}
                  </button>
                </div>
                <input
                  type="password"
                  placeholder="ใส่ API Key"
                  value={ag.api_key || ''}
                  onChange={(e) => {
                    const next = [...form.agents];
                    next[idx] = { ...ag, api_key: e.target.value };
                    setForm((prev) => ({ ...prev, agents: next }));
                  }}
                  className="mc-inset w-full px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none"
                />
                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="text"
                    placeholder="Model (เว้นว่างใช้ค่าเริ่มต้น)"
                    value={ag.model || ''}
                    onChange={(e) => {
                      const next = [...form.agents];
                      next[idx] = { ...ag, model: e.target.value };
                      setForm((prev) => ({ ...prev, agents: next }));
                    }}
                    className="mc-inset px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none"
                  />
                  <input
                    type="text"
                    placeholder="Custom Base URL (เช่น OpenRouter)"
                    value={ag.base_url || ''}
                    onChange={(e) => {
                      const next = [...form.agents];
                      next[idx] = { ...ag, base_url: e.target.value };
                      setForm((prev) => ({ ...prev, agents: next }));
                    }}
                    className="mc-inset px-3 py-1.5 bg-[#09070F] text-slate-200 outline-none"
                  />
                </div>
                {tr && (
                  <div className={`text-[11px] font-semibold ${tr.ok ? 'text-emerald-400' : 'text-rose-400'}`}>
                    {tr.message}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <div className="px-5 py-3 border-t border-[#241A3D] flex justify-end gap-2 bg-[#0C0915]">
          <button
            onClick={(e) => {
              fx(e);
              onClose();
            }}
            className="mc-btn px-4 py-1.5 bg-[#19122B] text-xs font-bold text-slate-300 cursor-pointer"
          >
            CANCEL
          </button>
          <button
            onClick={(e) => {
              fx(e);
              onSave(false);
            }}
            disabled={saving}
            className="mc-btn px-4 py-1.5 bg-purple-600/30 border-purple-500/50 text-purple-200 text-xs font-pixel cursor-pointer"
          >
            {saving ? 'SAVING...' : 'SAVE'}
          </button>
        </div>
      </div>
    </div>
  );
}
