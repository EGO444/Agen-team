// Web Audio API Sound & Calm C418-style Ambient Music Engine

let ctx = null;
let musicInterval = null;
let isMusicPlaying = false;

const STORAGE_KEY = 'agen_audio_settings';
const DEFAULT_AUDIO = { bgmVolume: 0.7, clickVolume: 0.7, sfxVolume: 0.7 };

function loadAudioSettings() {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return { ...DEFAULT_AUDIO };
    const parsed = JSON.parse(raw);
    return {
      bgmVolume: typeof parsed.bgmVolume === 'number' ? parsed.bgmVolume : 0.7,
      clickVolume: typeof parsed.clickVolume === 'number' ? parsed.clickVolume : 0.7,
      sfxVolume: typeof parsed.sfxVolume === 'number' ? parsed.sfxVolume : 0.7,
    };
  } catch {
    return { ...DEFAULT_AUDIO };
  }
}

let audioSettings = loadAudioSettings();

export function getAudioSettings() {
  return { ...audioSettings };
}

export function setAudioSettings(next) {
  audioSettings = { ...audioSettings, ...next };
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(audioSettings));
  } catch {
    // ignore storage quota errors
  }
  return { ...audioSettings };
}

function getCtx() {
  if (!ctx) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) ctx = new AudioCtx();
  }
  if (ctx && ctx.state === 'suspended') {
    ctx.resume();
  }
  return ctx;
}

export function playMcClick() {
  const vol = audioSettings.clickVolume;
  if (vol <= 0.005) return;
  const c = getCtx();
  if (!c) return;
  const now = c.currentTime;
  const osc = c.createOscillator();
  const gain = c.createGain();
  osc.type = 'square';
  osc.frequency.setValueAtTime(620, now);
  osc.frequency.exponentialRampToValueAtTime(240, now + 0.045);
  gain.gain.setValueAtTime(0.08 * vol, now);
  gain.gain.exponentialRampToValueAtTime(0.001, now + 0.045);
  osc.connect(gain);
  gain.connect(c.destination);
  osc.start(now);
  osc.stop(now + 0.05);
}

export function playXpPickup() {
  const vol = audioSettings.sfxVolume;
  if (vol <= 0.005) return;
  const c = getCtx();
  if (!c) return;
  const now = c.currentTime;
  [880, 1174.66].forEach((freq, i) => {
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq, now + i * 0.06);
    gain.gain.setValueAtTime(0.1 * vol, now + i * 0.06);
    gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.06 + 0.16);
    osc.connect(gain);
    gain.connect(c.destination);
    osc.start(now + i * 0.06);
    osc.stop(now + i * 0.06 + 0.17);
  });
}

export function playHandoffSound() {
  const vol = audioSettings.sfxVolume;
  if (vol <= 0.005) return;
  const c = getCtx();
  if (!c) return;
  const now = c.currentTime;
  [523.25, 659.25, 783.99, 1046.5].forEach((freq, i) => {
    const osc = c.createOscillator();
    const gain = c.createGain();
    osc.type = 'triangle';
    osc.frequency.setValueAtTime(freq, now + i * 0.07);
    gain.gain.setValueAtTime(0.1 * vol, now + i * 0.07);
    gain.gain.exponentialRampToValueAtTime(0.001, now + i * 0.07 + 0.25);
    osc.connect(gain);
    gain.connect(c.destination);
    osc.start(now + i * 0.07);
    osc.stop(now + i * 0.07 + 0.26);
  });
}

function playSoftNote(freq, duration = 2.4, baseVol = 0.045) {
  const vol = baseVol * audioSettings.bgmVolume;
  if (vol <= 0.0005) return;
  const c = getCtx();
  if (!c) return;
  const now = c.currentTime;
  const osc = c.createOscillator();
  const gain = c.createGain();
  osc.type = 'sine';
  osc.frequency.setValueAtTime(freq, now);
  gain.gain.setValueAtTime(0.0005, now);
  gain.gain.linearRampToValueAtTime(vol, now + 0.08);
  gain.gain.exponentialRampToValueAtTime(0.0005, now + duration);
  osc.connect(gain);
  gain.connect(c.destination);
  osc.start(now);
  osc.stop(now + duration + 0.05);
}

// Gentle C418-inspired ambient chord progression (Fmaj7 -> Em7 -> Dm7 -> Cmaj7)
const AMBIENT_CHORDS = [
  [349.23, 440.0, 523.25, 659.25],
  [329.63, 392.0, 493.88, 587.33],
  [293.66, 349.23, 440.0, 523.25],
  [261.63, 329.63, 392.0, 493.88],
];

export function toggleAmbientMusic() {
  if (isMusicPlaying) {
    clearInterval(musicInterval);
    musicInterval = null;
    isMusicPlaying = false;
    return false;
  }

  getCtx();
  let step = 0;
  const playBar = () => {
    const chord = AMBIENT_CHORDS[step % AMBIENT_CHORDS.length];
    chord.forEach((note, idx) => {
      setTimeout(() => {
        if (isMusicPlaying) playSoftNote(note, 2.8, 0.05);
      }, idx * 240);
    });
    step += 1;
  };

  isMusicPlaying = true;
  playBar();
  musicInterval = setInterval(playBar, 3200);
  return true;
}

export function spawnPixelBurst(x, y) {
  const colors = ['#5BB450', '#2ED1E3', '#FACC15', '#FF6B4A', '#A855F7'];
  for (let i = 0; i < 6; i++) {
    const el = document.createElement('div');
    el.className = 'mc-particle';
    const angle = (Math.PI * 2 * i) / 6 + (Math.random() - 0.5) * 0.5;
    const dist = 18 + Math.random() * 20;
    el.style.left = `${x - 3}px`;
    el.style.top = `${y - 3}px`;
    el.style.backgroundColor = colors[i % colors.length];
    el.style.setProperty('--tx', `${Math.cos(angle) * dist}px`);
    el.style.setProperty('--ty', `${Math.sin(angle) * dist}px`);
    document.body.appendChild(el);
    setTimeout(() => el.remove(), 450);
  }
}
