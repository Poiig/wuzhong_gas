#!/usr/bin/env bash
# 把根目录 scripts/、requirements.txt、CHANGELOG.md 同步到 Add-on 构建目录
# Supervisor 更新弹窗只读 addon 目录内的 CHANGELOG.md，根目录那份不够。
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ADDON="$ROOT/addon/ha_wuzhong_gas"
mkdir -p "$ADDON/scripts"
rsync -a --delete \
  --exclude '__pycache__' --exclude '*.pyc' --exclude 'sync_addon.sh' \
  "$ROOT/scripts/" "$ADDON/scripts/"
cp "$ROOT/requirements.txt" "$ADDON/requirements.txt"
if [[ -f "$ROOT/CHANGELOG.md" ]]; then
  cp "$ROOT/CHANGELOG.md" "$ADDON/CHANGELOG.md"
fi
echo "已同步 → $ADDON/scripts、requirements.txt、CHANGELOG.md"
