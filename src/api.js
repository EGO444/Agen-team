const DEFAULT_LOCAL_API = 'http://localhost:8765';
const ENV_API = typeof import.meta !== 'undefined' && import.meta.env?.VITE_API_URL ? import.meta.env.VITE_API_URL : '';

export function isElectronApp() {
  return typeof navigator !== 'undefined' && /Electron/i.test(navigator.userAgent || '');
}

export function getClientPlatform() {
  return isElectronApp() ? 'desktop' : 'mobile';
}

export function getApiBase() {
  const saved = localStorage.getItem('agen_api_base');
  if (saved) return saved.replace(/\/+$/, '');
  if (ENV_API) return ENV_API.replace(/\/+$/, '');
  return DEFAULT_LOCAL_API;
}

export function setApiBase(url) {
  const clean = (url || '').trim().replace(/\/+$/, '');
  if (clean) localStorage.setItem('agen_api_base', clean);
  else localStorage.removeItem('agen_api_base');
}

export function getAuthToken() {
  return localStorage.getItem('agen_auth_token') || '';
}

export function setAuthToken(token) {
  if (token) localStorage.setItem('agen_auth_token', token);
  else localStorage.removeItem('agen_auth_token');
}

export function getAuthUser() {
  try {
    const raw = localStorage.getItem('agen_auth_user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function setAuthUser(user) {
  if (user) localStorage.setItem('agen_auth_user', JSON.stringify(user));
  else localStorage.removeItem('agen_auth_user');
}

export function logoutApi() {
  setAuthToken('');
  setAuthUser(null);
}

function authHeaders(extra = {}) {
  const token = getAuthToken();
  return token ? { ...extra, Authorization: `Bearer ${token}` } : extra;
}

async function apiFetch(path, options = {}) {
  const res = await fetch(`${getApiBase()}${path}`, {
    ...options,
    headers: authHeaders(options.headers || {}),
  });
  return res;
}

export async function registerApi(email, password, customApiBase = null) {
  if (customApiBase !== null) setApiBase(customApiBase);
  const res = await fetch(`${getApiBase()}/auth/register`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) return { ok: false, error: data.detail || 'สมัครสมาชิกไม่สำเร็จ' };
  setAuthToken(data.token);
  setAuthUser(data.user);
  return { ok: true, user: data.user };
}

export async function loginApi(email, password, customApiBase = null) {
  if (customApiBase !== null) setApiBase(customApiBase);
  const res = await fetch(`${getApiBase()}/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) return { ok: false, error: data.detail || 'เข้าสู่ระบบไม่สำเร็จ' };
  setAuthToken(data.token);
  setAuthUser(data.user);
  return { ok: true, user: data.user };
}

export async function getMeApi() {
  const res = await apiFetch('/auth/me');
  if (!res.ok) return null;
  return res.json();
}

export async function getAgents() {
  const res = await apiFetch('/agents');
  if (res.status === 401) return { unauthorized: true };
  return res.ok ? res.json() : null;
}

export async function getProjects() {
  const res = await apiFetch('/projects');
  if (res.status === 401) return { unauthorized: true };
  return res.ok ? res.json() : null;
}

export async function getProjectDetail(id) {
  const res = await apiFetch(`/projects/${id}`);
  return res.ok ? res.json() : null;
}

export async function createProject(title) {
  const res = await apiFetch('/projects', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  });
  return res.ok ? res.json() : null;
}

export async function renameProjectApi(id, title) {
  await apiFetch(`/projects/${id}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ title }),
  });
}

export async function deleteProjectApi(id) {
  await apiFetch(`/projects/${id}`, { method: 'DELETE' });
}

export async function runProjectTask(id, prompt, preferredAgent) {
  await apiFetch(`/projects/${id}/run`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      prompt,
      preferred_agent: preferredAgent,
      client_platform: getClientPlatform(),
    }),
  });
}

export async function simulateAgentLimit(agentId, seconds = 20) {
  await apiFetch(`/agents/${agentId}/simulate-limit?seconds=${seconds}`, {
    method: 'POST',
  });
}

export async function resetAgentApi(agentId) {
  await apiFetch(`/agents/${agentId}/reset`, { method: 'POST' });
}

export async function getSettings() {
  const res = await apiFetch('/settings');
  return res.ok ? res.json() : null;
}

export async function saveSettingsApi(payload) {
  await apiFetch('/settings', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function getPlugins() {
  const res = await apiFetch('/plugins');
  return res.ok ? res.json() : null;
}

export async function addPluginApi(payload) {
  const res = await apiFetch('/plugins', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.ok ? res.json() : null;
}

export async function togglePluginApi(id, enabled) {
  await apiFetch(`/plugins/${id}/toggle`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ enabled }),
  });
}

export async function deletePluginApi(id) {
  await apiFetch(`/plugins/${id}`, { method: 'DELETE' });
}

export async function testAgentApi(agentId) {
  const res = await apiFetch(`/agents/${agentId}/test`, { method: 'POST' });
  return res.ok ? res.json() : { ok: false, message: 'เชื่อมต่อ Backend ไม่ได้' };
}

export async function getMemories() {
  const res = await apiFetch('/memories');
  return res.ok ? res.json() : { memories: [] };
}

export async function addMemoryApi(content) {
  const res = await apiFetch('/memories', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ content }),
  });
  return res.ok ? res.json() : null;
}

export async function deleteMemoryApi(id) {
  await apiFetch(`/memories/${id}`, { method: 'DELETE' });
}

export async function getSchedules() {
  const res = await apiFetch('/schedules');
  return res.ok ? res.json() : { schedules: [] };
}

export async function addScheduleApi(payload) {
  const res = await apiFetch('/schedules', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.ok ? res.json() : null;
}

export async function deleteScheduleApi(id) {
  await apiFetch(`/schedules/${id}`, { method: 'DELETE' });
}

export async function getLineConfig() {
  const res = await apiFetch('/line/config');
  return res.ok ? res.json() : null;
}

export async function saveLineConfigApi(payload) {
  const res = await apiFetch('/line/config', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  return res.ok ? res.json() : null;
}

export async function startLineTunnelApi() {
  const res = await apiFetch('/line/tunnel/start', { method: 'POST' });
  return res.ok ? res.json() : { ok: false, error: 'เชื่อมต่อ Backend ไม่ได้' };
}

export async function stopLineTunnelApi() {
  await apiFetch('/line/tunnel/stop', { method: 'POST' });
}
