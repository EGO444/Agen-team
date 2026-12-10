#!/bin/bash
set -e
cd /Users/mr.x/Desktop/agen

echo "1/4 Building UI & installing Python Pro libs..."
npm run build
if [ -f "agent-engine/.venv/bin/pip" ]; then
  agent-engine/.venv/bin/pip install -q -r agent-engine/requirements.txt
fi

echo "2/4 Backing up database..."
if [ -f "Agen Team.app/Contents/Resources/agent-engine/agen_state.db" ]; then
  cp "Agen Team.app/Contents/Resources/agent-engine/agen_state.db" /tmp/agen_state.db.bak
fi

echo "3/4 Packaging Agen Team.app..."
npx --yes electron-packager . "Agen Team" --platform=darwin --arch=arm64 --out=/tmp/agen-build --overwrite --ignore="^/Agen Team\.app"
rm -rf "Agen Team.app"
mv "/tmp/agen-build/Agen Team-darwin-arm64/Agen Team.app" .

echo "4/4 Copying agent-engine (preserving .venv symlinks)..."
cp -a agent-engine "Agen Team.app/Contents/Resources/"
if [ -f /tmp/agen_state.db.bak ]; then
  mv /tmp/agen_state.db.bak "Agen Team.app/Contents/Resources/agent-engine/agen_state.db"
fi

echo "✅ เสร็จเรียบร้อย! เปิด Agen Team.app ใช้งานได้เลยครับ"
