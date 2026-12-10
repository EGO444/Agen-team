import React, { useState } from 'react';
import { X, Mail, Lock, Globe, LogOut, Smartphone, Laptop } from 'lucide-react';
import { getApiBase, setApiBase, getAuthUser, isElectronApp, loginApi, registerApi, logoutApi } from './api.js';
import { playMcClick } from './soundEngine.js';

export default function AuthModal({ open, onClose, onSuccess }) {
  const [mode, setMode] = useState('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [serverUrl, setServerUrl] = useState(getApiBase);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  if (!open) return null;
  const user = getAuthUser();
  const isDesktop = isElectronApp();

  const handleSubmit = async (e) => {
    e.preventDefault();
    playMcClick();
    setError('');
    setLoading(true);
    try {
      const fn = mode === 'login' ? loginApi : registerApi;
      const res = await fn(email, password, serverUrl);
      if (!res.ok) setError(res.error || 'เกิดข้อผิดพลาด');
      else { onSuccess?.(res.user); onClose(); }
    } catch { setError('เชื่อมต่อ Server ไม่ได้ กรุณาตรวจสอบ URL'); }
    finally { setLoading(false); }
  };

  return (
    <div onClick={onClose} className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div onClick={(e) => e.stopPropagation()} className="mc-panel w-full max-w-md bg-[#110D1C] border-[#2D214A] overflow-hidden shadow-2xl">
        <div className="px-5 py-3.5 bg-[#0C0915] border-b border-[#241A3D] flex items-center justify-between">
          <div className="flex items-center gap-2 text-purple-300 font-pixel text-xs">
            {isDesktop ? <Laptop className="w-4 h-4" /> : <Smartphone className="w-4 h-4" />}
            <span>CLOUD SYNC · EMAIL</span>
          </div>
          <button onClick={onClose} className="mc-btn p-1 bg-rose-500/20 border-rose-500/40 text-rose-300 cursor-pointer"><X className="w-3.5 h-3.5" /></button>
        </div>
        <div className="p-5 space-y-3.5 text-xs text-slate-200">
          <div className="p-3 rounded-lg bg-purple-500/10 border border-purple-500/30 text-purple-200">
            {isDesktop ? 'ล็อกอินด้วยอีเมลเดียวกันบน Mac และมือถือเพื่อซิงก์แชทข้ามเครื่อง' : 'โหมดมือถือ (PWA): ซิงก์แชทผ่านอีเมลเดียวกับ Mac (ปิดการสั่งควบคุม Mac บนมือถือ)'}
          </div>
          {user && (
            <div className="p-3 rounded-lg bg-[#19122B] border border-purple-500/30 flex items-center justify-between">
              <div><div className="text-[10px] text-purple-300 font-pixel">LOGGED IN</div><div className="font-bold text-white">{user.email}</div></div>
              <button onClick={() => { playMcClick(); logoutApi(); onSuccess?.(null); onClose(); }} className="mc-btn flex items-center gap-1 px-2.5 py-1.5 bg-rose-500/20 border-rose-500/40 text-rose-300 font-pixel cursor-pointer"><LogOut className="w-3.5 h-3.5" /> LOGOUT</button>
            </div>
          )}
          <div className="flex gap-2">
            <button type="button" onClick={() => { playMcClick(); setMode('login'); setError(''); }} className={`px-3 py-1.5 rounded font-pixel text-[11px] cursor-pointer ${mode === 'login' ? 'bg-purple-600 text-white' : 'bg-[#19122B] text-slate-400'}`}>LOGIN</button>
            <button type="button" onClick={() => { playMcClick(); setMode('register'); setError(''); }} className={`px-3 py-1.5 rounded font-pixel text-[11px] cursor-pointer ${mode === 'register' ? 'bg-purple-600 text-white' : 'bg-[#19122B] text-slate-400'}`}>REGISTER</button>
          </div>
          <form onSubmit={handleSubmit} className="space-y-2.5">
            <label className="block space-y-1"><span className="text-[10px] font-pixel text-slate-400 flex items-center gap-1"><Globe className="w-3 h-3 text-purple-400" /> CLOUD URL</span><input type="url" required value={serverUrl} onChange={(e) => setServerUrl(e.target.value)} className="mc-inset w-full px-3 py-2 bg-[#09070F] text-slate-100 outline-none" /></label>
            <label className="block space-y-1"><span className="text-[10px] font-pixel text-slate-400 flex items-center gap-1"><Mail className="w-3 h-3 text-purple-400" /> EMAIL</span><input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="mc-inset w-full px-3 py-2 bg-[#09070F] text-slate-100 outline-none" /></label>
            <label className="block space-y-1"><span className="text-[10px] font-pixel text-slate-400 flex items-center gap-1"><Lock className="w-3 h-3 text-purple-400" /> PASSWORD</span><input type="password" required minLength={4} value={password} onChange={(e) => setPassword(e.target.value)} className="mc-inset w-full px-3 py-2 bg-[#09070F] text-slate-100 outline-none" /></label>
            {error && <div className="p-2 rounded bg-rose-500/15 border border-rose-500/40 text-rose-300">{error}</div>}
            <button type="submit" disabled={loading} className="mc-btn w-full py-2.5 bg-purple-600 hover:bg-purple-500 text-white font-pixel cursor-pointer">{loading ? 'CONNECTING...' : mode === 'login' ? 'LOGIN & SYNC' : 'CREATE ACCOUNT'}</button>
          </form>
          {isDesktop && <button type="button" onClick={() => { playMcClick(); setApiBase('http://localhost:8765'); logoutApi(); onSuccess?.(null); onClose(); }} className="w-full py-1.5 text-center text-[11px] text-slate-400 hover:text-purple-300 cursor-pointer">สลับกลับ Local Mac (localhost:8765)</button>}
        </div>
      </div>
    </div>
  );
}
