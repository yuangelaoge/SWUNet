#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_SUPPORT="${HOME}/Library/Application Support/SWUNet"
USER_APPS="${HOME}/Applications"
APP_BUNDLE="${USER_APPS}/SWUNet.app"
LOCAL_BIN="${HOME}/.local/bin"
LAUNCH_DIR="${HOME}/Library/LaunchAgents"
UID_NUM="$(id -u)"

mkdir -p "${APP_SUPPORT}" "${USER_APPS}" "${LOCAL_BIN}" "${LAUNCH_DIR}"

# 1. Build app bundle
"${SCRIPT_DIR}/build.sh" "local"

# 2. Stop existing services if running
launchctl bootout "gui/${UID_NUM}/com.swunet.menubar" 2>/dev/null || true
launchctl bootout "gui/${UID_NUM}/com.swunet.daemon" 2>/dev/null || true
pkill -f "SWUNet.app/Contents/MacOS/SWUNet" 2>/dev/null || true

# 3. Install app bundle & CLI
rm -rf "${APP_BUNDLE}"
cp -R "${SCRIPT_DIR}/dist/SWUNet.app" "${APP_BUNDLE}"
cp "${SCRIPT_DIR}/swunet.py" "${APP_SUPPORT}/swunet.py"
chmod +x "${APP_SUPPORT}/swunet.py"
ln -sf "${APP_SUPPORT}/swunet.py" "${LOCAL_BIN}/swunet"
rm -rf "${SCRIPT_DIR}/dist"

# 4. Write LaunchAgents
cat > "${LAUNCH_DIR}/com.swunet.daemon.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.swunet.daemon</string>
    <key>ProgramArguments</key>
    <array>
        <string>/usr/bin/python3</string>
        <string>${APP_SUPPORT}/swunet.py</string>
        <string>daemon</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>${APP_SUPPORT}/daemon.stdout.log</string>
    <key>StandardErrorPath</key>
    <string>${APP_SUPPORT}/daemon.stderr.log</string>
</dict>
</plist>
EOF

cat > "${LAUNCH_DIR}/com.swunet.menubar.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.swunet.menubar</string>
    <key>ProgramArguments</key>
    <array>
        <string>${APP_BUNDLE}/Contents/MacOS/SWUNet</string>
        <string>--background</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>
    <key>LimitLoadToSessionType</key>
    <string>Aqua</string>
</dict>
</plist>
EOF

# 5. Start services & open control window
launchctl bootstrap "gui/${UID_NUM}" "${LAUNCH_DIR}/com.swunet.daemon.plist"
launchctl bootstrap "gui/${UID_NUM}" "${LAUNCH_DIR}/com.swunet.menubar.plist"
sleep 1
open "${APP_BUNDLE}"

echo ""
echo "SWUNet 安装完成！"
echo "- 应用位置: ${APP_BUNDLE}"
echo "- 命令行工具: ${LOCAL_BIN}/swunet"
echo "请在弹出的控制面板中点击「⚙️ 账号设置」填写校园网账号与密码。"
