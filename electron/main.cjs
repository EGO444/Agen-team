const { app, BrowserWindow, globalShortcut, Tray, Menu, nativeImage } = require('electron');
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

let pyProcess = null;
let mainWindow = null;
let tray = null;

function getEngineDir() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, 'agent-engine');
  }
  return path.join(__dirname, '../agent-engine');
}

function startPythonBackend() {
  const engineDir = getEngineDir();
  const venvPython = path.join(engineDir, '.venv/bin/python');
  const pythonCmd = fs.existsSync(venvPython) ? venvPython : 'python3';
  const logFd = fs.openSync('/tmp/agen-backend.log', 'a');

  pyProcess = spawn(pythonCmd, ['server.py'], {
    cwd: engineDir,
    stdio: ['ignore', logFd, logFd],
  });

  pyProcess.on('error', (err) => {
    console.error('Failed to start Python backend:', err);
  });
}

function stopPythonBackend() {
  if (pyProcess && !pyProcess.killed) {
    pyProcess.kill('SIGTERM');
    pyProcess = null;
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1320,
    height: 840,
    minWidth: 960,
    minHeight: 640,
    titleBarStyle: 'hiddenInset',
    trafficLightPosition: { x: 16, y: 16 },
    backgroundColor: '#09070F',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
    },
  });

  if (process.env.VITE_DEV_SERVER_URL) {
    mainWindow.loadURL(process.env.VITE_DEV_SERVER_URL);
  } else {
    mainWindow.loadFile(path.join(__dirname, '../dist/index.html'));
  }
}

app.whenReady().then(() => {
  startPythonBackend();
  createWindow();

  globalShortcut.register('CommandOrControl+Shift+Space', () => {
    if (!mainWindow) return;
    if (mainWindow.isVisible() && mainWindow.isFocused()) {
      mainWindow.hide();
    } else {
      mainWindow.show();
      mainWindow.focus();
    }
  });

  try {
    tray = new Tray(nativeImage.createEmpty());
    tray.setTitle('🤖');
    tray.setToolTip('Agen Team (Cmd+Shift+Space)');
    tray.setContextMenu(
      Menu.buildFromTemplate([
        { label: 'แสดง Agen Team', click: () => { mainWindow?.show(); mainWindow?.focus(); } },
        { label: 'ซ่อนหน้าต่าง', click: () => mainWindow?.hide() },
        { type: 'separator' },
        { label: 'ออก', click: () => app.quit() },
      ])
    );
  } catch {}
});

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
});

app.on('before-quit', stopPythonBackend);
app.on('window-all-closed', () => {
  stopPythonBackend();
  if (process.platform !== 'darwin') app.quit();
});
