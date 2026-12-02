#!/usr/bin/env bash
# 把根目录 scripts/ 与 requirements.txt 同步到 Add-on 构建目录
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ADDON="$ROOT/addon/ha_wuzhong_gas"
mkdir -p "$ADDON/scripts"
rsync -a --delete \
  --exclude '__pycache__' --exclude '*.pyc' --exclude 'sync_addon.sh' \
  "$ROOT/scripts/" "$ADDON/scripts/"
cp "$ROOT/requirements.txt" "$ADDON/requirements.txt"
echo "已同步 → $ADDON/scripts 与 requirements.txt"
