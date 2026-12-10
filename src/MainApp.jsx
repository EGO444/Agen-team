import React, { useState, useEffect, useRef } from 'react';
import {
  PanelLeft,
  PanelRight,
  Loader2,
  PauseCircle,
  CheckCircle2,
  Music,
  VolumeX,
  SlidersHorizontal,
  Cpu,
  X,
  Trash2,
  Plus,
  UserCheck,
  Smartphone,
} from 'lucide-react';
import Sidebar from './Sidebar.jsx';
import ChatArea from './ChatArea.jsx';
import RightDrawer from './RightDrawer.jsx';
import SettingsModal from './SettingsModal.jsx';
import PluginsModal from './PluginsModal.jsx';
import AuthModal from './AuthModal.jsx';
import {
  getAgents,
  getProjects,
  getProjectDetail,
  createProject,
  renameProjectApi,
  deleteProjectApi,
  runProjectTask,
  simulateAgentLimit,
  resetAgentApi,
  getSettings,
  saveSettingsApi,
  getPlugins,
  addPluginApi,
  togglePluginApi,
  deletePluginApi,
  getMemories,
  addMemoryApi,
  deleteMemoryApi,
  getSchedules,
  addScheduleApi,
  deleteScheduleApi,
  getLineConfig,
  saveLineConfigApi,
  getAuthUser,
  isElectronApp,
} from './api.js';
import {
  playMcClick,
  playHandoffSound,
  toggleAmbientMusic,
  spawnPixelBurst,
  getAudioSettings,
  setAudioSettings,
} from './soundEngine.js';

export default function MainApp() {
  const [sidebarOpen, setSidebarOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true
  );
  const [drawerOpen, setDrawerOpen] = useState(() =>
    typeof window !== 'undefined' ? window.innerWidth >= 768 : true
  );
  const [drawerTab, setDrawerTab] = useState('artifact');
  const [backendOnline, setBackendOnline] = useState(false);
  const [demoMode, setDemoMode] = useState(true);
  const [agents, setAgents] = useState([]);
  const [projects, setProjects] = useState([]);
  const [activeProjectId, setActiveProjectId] = useState(null);
  const [activeProject, setActiveProject] = useState(null);
  const [input, setInput] = useState('');
  const [selectedMode, setSelectedMode] = useState('auto');
  const [copied, setCopied] = useState(false);
  const [toast, setToast] = useState('');
  const [musicOn, setMusicOn] = useState(false);
  const [mixerOpen, setMixerOpen] = useState(false);
  const [audioCfg, setAudioCfg] = useState(getAudioSettings);

  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settingsForm, setSettingsForm] = useState({ demo_mode: true, agents: [] });
  const [savingSettings, setSavingSettings] = useState(false);
  const [pluginsOpen, setPluginsOpen] = useState(false);
  const [plugins, setPlugins] = useState([]);

  const [authOpen, setAuthOpen] = useState(false);
  const [authUser, setAuthUser] = useState(getAuthUser);

  const [hubOpen, setHubOpen] = useState(false);
  const [hubTab, setHubTab] = useState('line');
  const [memories, setMemories] = useState([]);
  const [newMemory, setNewMemory] = useState('');
  const [schedules, setSchedules] = useState([]);
  const [newSched, setNewSched] = useState({ title: '', prompt: '', interval_minutes: 60 });
  const [lineForm, setLineForm] = useState({ channel_secret: '', channel_access_token: '', user_id: '' });

  const [appTheme, setAppTheme] = useState('purple');
  const themeTimerRef = useRef(null);
  const chatEndRef = useRef(null);
  const lastMsgCountRef = useRef(0);
  const lastSeenAssistantIdRef = useRef(null);

  const triggerAgentTheme = (agentId) => {
    const map = {
      gemini: 'gemini',
      gpt: 'gpt',
      claude: 'claude',
      studio: 'studio',
    };
    const nextTheme = map[agentId];
    if (!nextTheme) return;
    setAppTheme(nextTheme);
    if (themeTimerRef.current) clearTimeout(themeTimerRef.current);
    themeTimerRef.current = setTimeout(() => {
      setAppTheme('purple');
    }, 3000);
  };

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', appTheme);
  }, [appTheme]);

  const loadHubData = async () => {
    const [mData, sData, lData] = await Promise.all([getMemories(), getSchedules(), getLineConfig()]);
    if (mData?.memories) setMemories(mData.memories);
    if (sData?.schedules) setSchedules(sData.schedules);
    if (lData) {
      setLineForm({
        channel_secret: lData.channel_secret || '',
        channel_access_token: lData.channel_access_token || '',
        user_id: lData.user_id || '',
      });
    }
  };

  const updateAudioVol = (key, val) => {
    const next = setAudioSettings({ ...audioCfg, [key]: Number(val) });
    setAudioCfg(next);
  };

  const showToast = (msg) => {
    setToast(msg);
    setTimeout(() => setToast(''), 2200);
  };

  const fetchAll = async (pid = activeProjectId) => {
    try {
      const [agData, prData, plData, preDetail] = await Promise.all([
        getAgents(),
        getProjects(),
        getPlugins(),
        pid ? getProjectDetail(pid) : Promise.resolve(null),
      ]);
      if (agData?.unauthorized || prData?.unauthorized) {
        setBackendOnline(true);
        setAuthOpen(true);
        return;
      }
      if (!agData || !prData) return;

      setBackendOnline(true);
      setDemoMode(agData.demo_mode);
      setAgents(agData.agents || []);
      setProjects(prData.projects || []);
      if (plData?.plugins) setPlugins(plData.plugins);

      const targetId = pid || (prData.projects?.[0]?.id ?? null);
      if (targetId) {
        if (!pid) setActiveProjectId(targetId);
        const detailData = pid && preDetail ? preDetail : await getProjectDetail(targetId);
        if (detailData) {
          const msgs = detailData.project?.messages || [];
          const latestAssistant = [...msgs].reverse().find((m) => m.type === 'assistant' && m.agent_id);
          if (lastSeenAssistantIdRef.current === null && msgs.length > 0) {
            lastSeenAssistantIdRef.current = latestAssistant ? latestAssistant.id : 0;
          } else if (latestAssistant && latestAssistant.id !== lastSeenAssistantIdRef.current) {
            lastSeenAssistantIdRef.current = latestAssistant.id;
            triggerAgentTheme(latestAssistant.agent_id);
          }
          if (msgs.length > lastMsgCountRef.current && lastMsgCountRef.current > 0) {
            const latest = msgs[msgs.length - 1];
            if (latest?.type === 'handoff') playHandoffSound();
          }
          lastMsgCountRef.current = msgs.length;
          setActiveProject(detailData.project);
        }
      }
    } catch {
      setBackendOnline(false);
    }
  };

  useEffect(() => {
    fetchAll();
    const delay = activeProject?.status === 'PAUSED' || agents.some((a) => a.status === 'WORKING') ? 1000 : 3000;
    const interval = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      fetchAll();
    }, delay);
    return () => clearInterval(interval);
  }, [activeProjectId, activeProject?.status, agents.some((a) => a.status === 'WORKING')]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [activeProject?.messages?.length]);

  const handleNewProject = async () => {
    const data = await createProject(`World #${projects.length + 1}`);
    if (data?.project) {
      lastMsgCountRef.current = 0;
      setActiveProjectId(data.project.id);
      setActiveProject(data.project);
      fetchAll(data.project.id);
    } else {
      showToast('ยังเชื่อมต่อ Backend ไม่ได้ กรุณารอสักครู่หรือรีสตาร์ทแอป');
    }
  };

  const handleRenameProject = async (id, title) => {
    await renameProjectApi(id, title);
    showToast('เปลี่ยนชื่อ World แล้ว');
    fetchAll(activeProjectId);
  };

  const handleDeleteProject = async (id) => {
    await deleteProjectApi(id);
    showToast('ลบ World แล้ว');
    const nextId = id === activeProjectId ? null : activeProjectId;
    lastMsgCountRef.current = 0;
    setActiveProjectId(nextId);
    fetchAll(nextId);
  };

  const handleSend = async (promptText) => {
    const text = (promptText ?? input).trim();
    if (!text) return;
    if (!activeProjectId) {
      showToast('ยังไม่มี Workspace หรือ Backend ออฟไลน์อยู่');
      return;
    }

    const low = text.toLowerCase();
    let modeToUse = selectedMode;
    if (
      low.includes('ปิดโหมดประชุม') ||
      low.includes('ปิดห้องประชุม') ||
      low.includes('ออกจากห้องประชุม')
    ) {
      setSelectedMode('auto');
      setInput('');
      showToast('ปิดโหมดห้องประชุม กลับเป็น Auto Router แล้ว');
      return;
    }
    if (
      low.includes('เปิดโหมดประชุม') ||
      low.includes('เปิดห้องประชุม') ||
      low === 'โหมดประชุม' ||
      low === 'โหมดห้องประชุม'
    ) {
      setSelectedMode('meeting_room');
      modeToUse = 'meeting_room';
      showToast('เปิดโหมดห้องประชุม 4 AI แล้ว! พิมพ์คำถามได้เลย');
      if (text.length <= 22) {
        setInput('');
        return;
      }
    }

    setInput('');
    setActiveProject((prev) =>
      prev
        ? {
            ...prev,
            status: 'RUNNING',
            messages: [
              ...(prev.messages || []),
              {
                id: `opt-${Date.now()}`,
                type: 'user',
                content: text,
                created_at: Date.now() / 1000,
              },
            ],
          }
        : prev
    );
    await runProjectTask(activeProjectId, text, modeToUse);
    fetchAll(activeProjectId);
  };

  const handleSimulateLimit = async (agentId) => {
    await simulateAgentLimit(agentId, 20);
    fetchAll(activeProjectId);
  };

  const handleResetAgent = async (agentId) => {
    await resetAgentApi(agentId);
    showToast('รีเซ็ตโควตาพร้อมลุย!');
    fetchAll(activeProjectId);
  };

  const openSettings = async () => {
    const data = await getSettings();
    if (data) {
      setSettingsForm(data);
      setSettingsOpen(true);
    } else {
      showToast('ยังเชื่อมต่อ Backend ไม่ได้ กรุณารอสักครู่หรือรีสตาร์ทแอป');
    }
  };

  const saveSettings = async (keepOpen = false) => {
    setSavingSettings(true);
    await saveSettingsApi(settingsForm);
    setSavingSettings(false);
    if (!keepOpen) {
      setSettingsOpen(false);
      showToast('บันทึกการตั้งค่าเรียบร้อย');
    }
    fetchAll(activeProjectId);
  };

  const handleCopy = () => {
    const code = activeProject?.shared_state?.artifact_code || '';
    navigator.clipboard.writeText(code);
    setCopied(true);
    showToast('คัดลอก Artifact ลง Clipboard แล้ว');
    setTimeout(() => setCopied(false), 1800);
  };

  const handleToggleMusic = (e) => {
    playMcClick();
    if (e?.clientX) spawnPixelBurst(e.clientX, e.clientY);
    const playing = toggleAmbientMusic();
    setMusicOn(playing);
    showToast(playing ? 'เปิดเพลงบรรยากาศ Minecraft แล้ว ♪' : 'ปิดเพลงแล้ว');
  };

  const messages = activeProject?.messages || [];
  const sharedState = activeProject?.shared_state || {};
  const workingAgent =
    activeProject?.status === 'RUNNING'
      ? agents.find((a) => a.status === 'WORKING') || { name: activeProject?.active_agent || 'AI' }
      : null;
  const isPaused = activeProject?.status === 'PAUSED';

  const isMobile = !isElectronApp();

  return (
    <div data-theme={appTheme} className="theme-root agen-main flex h-screen w-screen bg-[#09070F] text-purple-50 overflow-hidden select-none relative">
      {toast && (
        <div className="mc-panel fixed top-4 left-1/2 -translate-x-1/2 z-50 flex items-center gap-2 px-4 py-2 bg-[#19122B] border-purple-500/45 text-purple-200 text-xs font-pixel shadow-lg">
          <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
          <span>{toast}</span>
        </div>
      )}

      {(sidebarOpen || drawerOpen) && (
        <div
          onClick={() => {
            setSidebarOpen(false);
            setDrawerOpen(false);
          }}
          className="md:hidden fixed inset-0 z-30 bg-black/65 backdrop-blur-xs"
        />
      )}

      {sidebarOpen && (
        <Sidebar
          projects={projects}
          activeProjectId={activeProjectId}
          onSelectProject={(id) => {
            lastMsgCountRef.current = 0;
            setActiveProjectId(id);
            if (window.innerWidth < 768) setSidebarOpen(false);
          }}
          onNewProject={handleNewProject}
          onRenameProject={handleRenameProject}
          onDeleteProject={handleDeleteProject}
          agents={agents}
          demoMode={demoMode}
          onSimulateLimit={handleSimulateLimit}
          onResetAgent={handleResetAgent}
          onOpenPlugins={() => setPluginsOpen(true)}
          onOpenSettings={openSettings}
          backendOnline={backendOnline}
          pluginsCount={plugins.filter((p) => p.enabled).length}
        />
      )}

      <main className="agen-main flex-1 flex flex-col min-w-0 bg-[#09070F]">
        <header
          style={{ WebkitAppRegion: 'drag' }}
          className={`agen-header h-13 border-b border-[#241A3D] flex items-center justify-between px-3 sm:px-4 shrink-0 bg-[#0D0A16] ${
            !sidebarOpen && !isMobile ? 'pl-22' : ''
          }`}
        >
          <div className="flex items-center gap-2 sm:gap-3 min-w-0" style={{ WebkitAppRegion: 'no-drag' }}>
            <button
              onClick={(e) => {
                playMcClick();
                spawnPixelBurst(e.clientX, e.clientY);
                setSidebarOpen(!sidebarOpen);
              }}
              className="mc-btn p-1.5 bg-[#19122B] text-purple-200 hover:text-white cursor-pointer shrink-0"
            >
              <PanelLeft className="w-4 h-4" />
            </button>
            <span className="text-xs sm:text-sm font-bold text-purple-50 truncate">
              {activeProject?.title || 'LOADING WORKSPACE...'}
            </span>
            {isMobile && (
              <span className="hidden sm:inline-flex items-center gap-1 text-[10px] font-pixel px-2 py-0.5 rounded bg-purple-500/15 border border-purple-500/35 text-purple-300 shrink-0">
                <Smartphone className="w-3 h-3" />
                PWA
              </span>
            )}
            {isPaused ? (
              <span className="hidden sm:flex items-center gap-1 text-[10px] font-pixel px-2.5 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 shrink-0">
                <PauseCircle className="w-3 h-3" />
                PAUSED
              </span>
            ) : workingAgent ? (
              <span className="flex items-center gap-1.5 text-[10px] font-pixel px-2 py-0.5 rounded bg-purple-500/20 border border-purple-500/40 text-purple-200 shrink-0">
                <Loader2 className="w-3 h-3 animate-spin" />
                {workingAgent.name}
              </span>
            ) : !backendOnline ? (
              <span className="hidden sm:inline text-[10px] font-pixel px-2.5 py-0.5 rounded bg-rose-500/15 border border-rose-500/30 text-rose-400 shrink-0">
                OFFLINE
              </span>
            ) : (
              <span className="hidden sm:inline text-[10px] font-pixel px-2.5 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/30 text-emerald-400 shrink-0">
                ONLINE
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 relative shrink-0" style={{ WebkitAppRegion: 'no-drag' }}>
            <button
              onClick={() => {
                playMcClick();
                setAuthOpen(true);
              }}
              title="เข้าสู่ระบบด้วยอีเมลเพื่อซิงก์แชทระหว่าง Mac และมือถือ"
              className="mc-btn flex items-center gap-1 px-2 sm:px-2.5 py-1 text-[10px] font-pixel bg-purple-600/25 border-purple-500/45 text-purple-200 hover:bg-purple-600/35 cursor-pointer max-w-28 sm:max-w-40"
            >
              <UserCheck className="w-3.5 h-3.5 shrink-0" />
              <span className="truncate">{authUser?.email || 'SYNC'}</span>
            </button>

            <button
              onClick={() => {
                playMcClick();
                loadHubData();
                setHubOpen(true);
              }}
              title="LINE Bot, ความจำกลาง, และตั้งเวลารันอัตโนมัติ"
              className="mc-btn flex items-center gap-1.5 px-2 sm:px-2.5 py-1 text-[10px] font-pixel bg-fuchsia-500/15 border-fuchsia-500/35 text-fuchsia-300 hover:bg-fuchsia-500/25 cursor-pointer"
            >
              <Cpu className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">HUB</span>
            </button>

            <button
              onClick={handleToggleMusic}
              title="เปิด/ปิดเพลงบรรยากาศ"
              className={`mc-btn hidden sm:flex items-center gap-1.5 px-2.5 py-1 text-[10px] font-pixel cursor-pointer ${
                musicOn
                  ? 'bg-purple-600/30 border-purple-500/50 text-purple-200'
                  : 'bg-[#19122B] text-slate-300 hover:text-white'
              }`}
            >
              {musicOn ? <Music className="w-3.5 h-3.5" /> : <VolumeX className="w-3.5 h-3.5" />}
              {musicOn ? 'BGM ON' : 'BGM'}
            </button>

            <button
              onClick={() => {
                playMcClick();
                setMixerOpen(!mixerOpen);
              }}
              title="ปรับระดับเสียง BGM / ปุ่ม / เอฟเฟกต์"
              className="mc-btn hidden sm:block p-1.5 bg-[#19122B] text-slate-300 hover:text-white cursor-pointer"
            >
              <SlidersHorizontal className="w-3.5 h-3.5" />
            </button>

            {mixerOpen && (
              <div className="mc-panel absolute right-0 top-10 z-50 w-56 bg-[#110D1C] border-[#2D214A] p-3 space-y-2.5 text-xs text-slate-200 shadow-xl">
                <div className="flex items-center justify-between font-pixel text-[10px] text-purple-300">
                  <span>SOUND MIXER</span>
                  <button onClick={() => setMixerOpen(false)} className="cursor-pointer hover:text-white">
                    <X className="w-3.5 h-3.5" />
                  </button>
                </div>
                <label className="block space-y-1">
                  <div className="flex justify-between text-slate-400"><span>BGM</span><span>{Math.round(audioCfg.bgmVolume * 100)}%</span></div>
                  <input type="range" min="0" max="1" step="0.05" value={audioCfg.bgmVolume} onChange={(e) => updateAudioVol('bgmVolume', e.target.value)} className="w-full accent-purple-500" />
                </label>
                <label className="block space-y-1">
                  <div className="flex justify-between text-slate-400"><span>CLICK</span><span>{Math.round(audioCfg.clickVolume * 100)}%</span></div>
                  <input type="range" min="0" max="1" step="0.05" value={audioCfg.clickVolume} onChange={(e) => updateAudioVol('clickVolume', e.target.value)} className="w-full accent-purple-500" />
                </label>
                <label className="block space-y-1">
                  <div className="flex justify-between text-slate-400"><span>SFX</span><span>{Math.round(audioCfg.sfxVolume * 100)}%</span></div>
                  <input type="range" min="0" max="1" step="0.05" value={audioCfg.sfxVolume} onChange={(e) => updateAudioVol('sfxVolume', e.target.value)} className="w-full accent-purple-500" />
                </label>
              </div>
            )}

            <button
              onClick={(e) => {
                playMcClick();
                spawnPixelBurst(e.clientX, e.clientY);
                setDrawerOpen(!drawerOpen);
              }}
              className="mc-btn p-1.5 bg-[#19122B] text-purple-200 hover:text-white cursor-pointer"
            >
              <PanelRight className="w-4 h-4" />
            </button>
          </div>
        </header>

        <ChatArea
          messages={messages}
          chatEndRef={chatEndRef}
          input={input}
          setInput={setInput}
          selectedMode={selectedMode}
          setSelectedMode={setSelectedMode}
          onSend={handleSend}
          backendOnline={backendOnline}
          workingAgent={workingAgent}
        />
      </main>

      {drawerOpen && (
        <RightDrawer
          drawerTab={drawerTab}
          setDrawerTab={setDrawerTab}
          sharedState={sharedState}
          copied={copied}
          onCopy={handleCopy}
        />
      )}

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        form={settingsForm}
        setForm={setSettingsForm}
        onSave={saveSettings}
        saving={savingSettings}
      />

      <PluginsModal
        open={pluginsOpen}
        onClose={() => setPluginsOpen(false)}
        plugins={plugins}
        onAddPlugin={async (payload) => {
          await addPluginApi(payload);
          showToast('เพิ่มปลั๊กอินใหม่แล้ว');
          fetchAll(activeProjectId);
        }}
        onTogglePlugin={async (id, enabled) => {
          await togglePluginApi(id, enabled);
          fetchAll(activeProjectId);
        }}
        onDeletePlugin={async (id) => {
          await deletePluginApi(id);
          showToast('ลบปลั๊กอินแล้ว');
          fetchAll(activeProjectId);
        }}
      />

      <AuthModal
        open={authOpen}
        onClose={() => setAuthOpen(false)}
        onSuccess={(user) => {
          setAuthUser(user);
          setActiveProjectId(null);
          setActiveProject(null);
          lastMsgCountRef.current = 0;
          fetchAll(null);
          showToast(user ? `ซิงก์บัญชี ${user.email} แล้ว` : 'สลับโหมดเรียบร้อย');
        }}
      />

      {hubOpen && (
        <div
          onClick={() => setHubOpen(false)}
          className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div
            onClick={(e) => e.stopPropagation()}
            className="mc-panel w-full max-w-xl bg-[#110D1C] border-[#2D214A] flex flex-col max-h-[85vh] shadow-2xl"
          >
            <div className="flex items-center justify-between px-4 py-3 bg-[#0C0915] border-b border-[#241A3D]">
              <span className="font-pixel text-xs text-purple-200">AGEN HUB · LINE / MEMORY / SCHEDULES</span>
              <button
                onClick={() => setHubOpen(false)}
                className="mc-btn p-1 bg-rose-500/20 text-rose-400 hover:bg-rose-500/30 cursor-pointer"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="flex gap-2 px-4 pt-3 border-b border-[#241A3D] bg-[#0C0915]">
              {[
                ['line', 'LINE BOT'],
                ['memory', `MEMORY (${memories.length})`],
                ['schedules', `SCHEDULES (${schedules.length})`],
              ].map(([id, label]) => (
                <button
                  key={id}
                  onClick={() => {
                    playMcClick();
                    setHubTab(id);
                  }}
                  className={`px-3 py-1.5 text-[11px] font-pixel rounded-t border-t border-x cursor-pointer ${
                    hubTab === id
                      ? 'bg-[#110D1C] border-[#2D214A] text-purple-300'
                      : 'bg-transparent border-transparent text-slate-400 hover:text-slate-200'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="p-4 overflow-y-auto space-y-3 text-xs flex-1 text-slate-200">
              {hubTab === 'line' && (
                <div className="space-y-3">
                  <p className="text-slate-400">
                    เชื่อมต่อ LINE Messaging API (2-Way Chat) ใส่ค่าจาก LINE Developers แล้วนำ URL +{' '}
                    <code className="px-1.5 py-0.5 rounded bg-[#09070F] text-purple-300 border border-[#241A3D]">/line/webhook</code>{' '}
                    ไปวางใน LINE Webhook
                  </p>
                  <input
                    placeholder="Channel Secret"
                    value={lineForm.channel_secret}
                    onChange={(e) => setLineForm({ ...lineForm, channel_secret: e.target.value })}
                    className="mc-inset w-full px-3 py-2 bg-[#09070F] text-slate-100 placeholder:text-slate-500 outline-none"
                  />
                  <input
                    placeholder="Channel Access Token"
                    value={lineForm.channel_access_token}
                    onChange={(e) => setLineForm({ ...lineForm, channel_access_token: e.target.value })}
                    className="mc-inset w-full px-3 py-2 bg-[#09070F] text-slate-100 placeholder:text-slate-500 outline-none"
                  />
                  <input
                    placeholder="LINE User ID (ระบบจะจำให้อัตโนมัติเมื่อทักบอทครั้งแรก)"
                    value={lineForm.user_id}
                    onChange={(e) => setLineForm({ ...lineForm, user_id: e.target.value })}
                    className="mc-inset w-full px-3 py-2 bg-[#09070F] text-slate-100 placeholder:text-slate-500 outline-none"
                  />
                  <button
                    onClick={async () => {
                      await saveLineConfigApi(lineForm);
                      showToast('บันทึกการตั้งค่า LINE Bot แล้ว');
                    }}
                    className="mc-btn px-4 py-2 bg-purple-600 hover:bg-purple-500 text-white font-pixel cursor-pointer"
                  >
                    SAVE LINE CONFIG
                  </button>
                </div>
              )}

              {hubTab === 'memory' && (
                <div className="space-y-3">
                  <div className="flex gap-2">
                    <input
                      placeholder="เพิ่มความจำถาวรข้าม Workspace (เช่น ชื่อเล่น, สไตล์โค้ด, ข้อมูลร้าน)..."
                      value={newMemory}
                      onChange={(e) => setNewMemory(e.target.value)}
                      className="mc-inset flex-1 px-3 py-2 bg-[#09070F] text-slate-100 placeholder:text-slate-500 outline-none"
                    />
                    <button
                      onClick={async () => {
                        if (!newMemory.trim()) return;
                        await addMemoryApi(newMemory.trim());
                        setNewMemory('');
                        loadHubData();
                      }}
                      className="mc-btn px-3 py-2 bg-purple-600 hover:bg-purple-500 text-white font-pixel cursor-pointer flex items-center gap-1"
                    >
                      <Plus className="w-3.5 h-3.5" /> ADD
                    </button>
                  </div>
                  <div className="space-y-2">
                    {memories.map((m) => (
                      <div key={m.id} className="mc-panel bg-[#19122B] p-2.5 flex items-center justify-between gap-2">
                        <span className="select-text text-slate-200">{m.content}</span>
                        <button
                          onClick={async () => {
                            await deleteMemoryApi(m.id);
                            loadHubData();
                          }}
                          className="text-rose-400 hover:text-rose-300 cursor-pointer shrink-0"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                    {memories.length === 0 && <p className="text-slate-500">ยังไม่มีความจำที่บันทึกไว้</p>}
                  </div>
                </div>
              )}

              {hubTab === 'schedules' && (
                <div className="space-y-3">
                  <div className="mc-panel bg-[#19122B] p-3 space-y-2">
                    <input
                      placeholder="ชื่องาน (เช่น เช็คฝนและ PM2.5)"
                      value={newSched.title}
                      onChange={(e) => setNewSched({ ...newSched, title: e.target.value })}
                      className="mc-inset w-full px-3 py-1.5 bg-[#09070F] text-slate-100 placeholder:text-slate-500 outline-none"
                    />
                    <input
                      placeholder="คำสั่งที่จะให้ทีม AI รันอัตโนมัติ..."
                      value={newSched.prompt}
                      onChange={(e) => setNewSched({ ...newSched, prompt: e.target.value })}
                      className="mc-inset w-full px-3 py-1.5 bg-[#09070F] text-slate-100 placeholder:text-slate-500 outline-none"
                    />
                    <div className="flex items-center gap-2 text-slate-300">
                      <span>ทุกๆ (นาที):</span>
                      <input
                        type="number"
                        min="1"
                        value={newSched.interval_minutes}
                        onChange={(e) => setNewSched({ ...newSched, interval_minutes: Number(e.target.value) })}
                        className="mc-inset w-24 px-2 py-1 bg-[#09070F] text-slate-100 outline-none"
                      />
                      <button
                        onClick={async () => {
                          if (!newSched.prompt.trim()) return;
                          await addScheduleApi(newSched);
                          setNewSched({ title: '', prompt: '', interval_minutes: 60 });
                          loadHubData();
                        }}
                        className="mc-btn ml-auto px-3 py-1.5 bg-purple-600 hover:bg-purple-500 text-white font-pixel cursor-pointer"
                      >
                        + CREATE SCHEDULE
                      </button>
                    </div>
                  </div>
                  <div className="space-y-2">
                    {schedules.map((s) => (
                      <div key={s.id} className="mc-panel bg-[#19122B] p-2.5 flex items-center justify-between gap-2">
                        <div>
                          <div className="font-bold text-slate-100">{s.title} (ทุก {s.interval_minutes} นาที)</div>
                          <div className="text-slate-400">{s.prompt}</div>
                        </div>
                        <button
                          onClick={async () => {
                            await deleteScheduleApi(s.id);
                            loadHubData();
                          }}
                          className="text-rose-400 hover:text-rose-300 cursor-pointer shrink-0"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    ))}
                    {schedules.length === 0 && <p className="text-slate-500">ยังไม่มีงานตั้งเวลาอัตโนมัติ</p>}
                  </div>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
