#!/usr/bin/env bash
set -euo pipefail

UID_NUM="$(id -u)"
LAUNCH_DIR="${HOME}/Library/LaunchAgents"

for label in com.swunet.menubar com.swunet.daemon; do
    launchctl bootout "gui/${UID_NUM}/${label}" 2>/dev/null || true
    rm -f "${LAUNCH_DIR}/${label}.plist"
done

pkill -f "SWUNet.app/Contents/MacOS/SWUNet" 2>/dev/null || true
rm -rf "${HOME}/Applications/SWUNet.app"
rm -f "${HOME}/.local/bin/swunet"

echo "已卸载 SWUNet 应用与开机自启项。"
echo "如需一并删除日志与配置，请手动执行: rm -rf \"${HOME}/Library/Application Support/SWUNet\""
