#!/usr/bin/env bash
set -euo pipefail

REPO="${AGY_LAUNCHER_REPO:-xiaolu219/antigravity-cli-launcher}"
BRANCH="${AGY_LAUNCHER_BRANCH:-main}"
WITH_RULES=0
NO_LAUNCH=0

for arg in "$@"; do
  case "$arg" in
    --with-rules) WITH_RULES=1 ;;
    --no-launch) NO_LAUNCH=1 ;;
    --repo=*) REPO="${arg#*=}" ;;
    --branch=*) BRANCH="${arg#*=}" ;;
  esac
done

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
OS_NAME="$(uname -s)"
if [[ "$OS_NAME" == "Darwin" ]]; then
  OS_KIND="macos"
else
  OS_KIND="linux"
fi

echo ""
echo "============================================================"
echo "  Antigravity CLI 快捷面板 · ${OS_KIND} 一键安装/升级工具"
echo "============================================================"
echo ""

SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  CAND="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [[ -f "$CAND/server.py" ]]; then
    SCRIPT_DIR="$CAND"
  fi
fi

TMP_DIR=""
cleanup() {
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

if [[ -z "$SCRIPT_DIR" ]]; then
  if [[ -z "$REPO" || "$REPO" == *"<OWNER>"* ]]; then
    echo "[提示] 未检测到本地源码目录，也未指定 GitHub 仓库。"
    echo "请下载并解压后在目录内运行 bash install.sh，或指定："
    echo "  AGY_LAUNCHER_REPO=\"你的GitHub用户名/仓库名\" bash install.sh"
    exit 1
  fi
  echo "[1/5] 正在从 GitHub 下载安装包: $REPO ($BRANCH) ..."
  TMP_DIR="$(mktemp -d)"
  curl -fsSL "https://codeload.github.com/${REPO}/tar.gz/refs/heads/${BRANCH}" | tar -xz -C "$TMP_DIR"
  SUB="$(find "$TMP_DIR" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
  if [[ -n "$SUB" && -f "$SUB/server.py" ]]; then
    SCRIPT_DIR="$SUB"
  else
    echo "[错误] 下载包中未找到 server.py。"
    exit 1
  fi
fi

echo "[2/5] 检测 Python 3 环境 ..."
if ! command -v python3 >/dev/null 2>&1; then
  echo "[中止] 未检测到 python3。"
  if [[ "$OS_KIND" == "macos" ]]; then
    echo "  请先运行: xcode-select --install  或  brew install python"
  else
    echo "  请先安装 Python 3（例如: sudo apt install python3）"
  fi
  exit 1
fi
PY3="$(command -v python3)"
echo "  已找到: $PY3"

echo "[3/5] 检测 Antigravity CLI (agy) ..."
if command -v agy >/dev/null 2>&1; then
  echo "  已安装 agy: $(command -v agy)"
else
  echo "  未检测到 agy CLI，正在调用官方脚本安装 ..."
  if curl -fsSL https://antigravity.google/cli/install.sh | bash; then
    echo "  agy CLI 安装完成！"
  else
    echo "  [提示] 自动安装 agy 失败（可能受网络/代理影响），面板将继续安装。"
    echo "  稍后可手动执行: curl -fsSL https://antigravity.google/cli/install.sh | bash"
  fi
fi

INSTALL_DIR="$HOME/.local/share/antigravity-cli-launcher"
BIN_DIR="$HOME/.local/bin"
echo "[4/5] 正在安装到: $INSTALL_DIR ..."

# Politely stop running panel server if any
curl -fsS -X POST -H "Content-Type: application/json" -d '{}' http://127.0.0.1:18440/api/shutdown >/dev/null 2>&1 || true
sleep 0.4

mkdir -p "$INSTALL_DIR/ui" "$INSTALL_DIR/scripts" "$INSTALL_DIR/templates" "$BIN_DIR"

for f in server.py launch.py launch.pyw presets.default.json uninstall.sh README.md LICENSE; do
  if [[ -f "$SCRIPT_DIR/$f" ]]; then
    cp "$SCRIPT_DIR/$f" "$INSTALL_DIR/$f"
  fi
done
cp "$SCRIPT_DIR/ui/index.html" "$INSTALL_DIR/ui/index.html"
cp "$SCRIPT_DIR/scripts/run_agy_session.sh" "$INSTALL_DIR/scripts/run_agy_session.sh"
if [[ -f "$SCRIPT_DIR/templates/GEMINI.md" ]]; then
  cp "$SCRIPT_DIR/templates/GEMINI.md" "$INSTALL_DIR/templates/GEMINI.md"
fi
if [[ -f "$SCRIPT_DIR/assets/AppIcon.icns" ]]; then
  cp "$SCRIPT_DIR/assets/AppIcon.icns" "$INSTALL_DIR/AppIcon.icns"
fi

chmod +x "$INSTALL_DIR/launch.py" "$INSTALL_DIR/scripts/run_agy_session.sh" "$INSTALL_DIR/uninstall.sh"

if [[ ! -f "$INSTALL_DIR/presets.json" ]]; then
  cp "$INSTALL_DIR/presets.default.json" "$INSTALL_DIR/presets.json"
else
  echo "  检测到已有 presets.json，已完整保留你的自定义按钮与偏好。"
fi

# CLI command shortcut: agy-panel
cat > "$BIN_DIR/agy-panel" <<EOF
#!/usr/bin/env bash
export PATH="\$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:\$PATH"
exec "$PY3" "$INSTALL_DIR/launch.py"
EOF
chmod +x "$BIN_DIR/agy-panel"

if [[ "$OS_KIND" == "macos" ]]; then
  DESKTOP_APP="$HOME/Desktop/Antigravity CLI 快捷面板.app"
  if [[ -w "/Applications" ]]; then
    PRIMARY_APP="/Applications/Antigravity CLI 快捷面板.app"
  else
    mkdir -p "$HOME/Applications"
    PRIMARY_APP="$HOME/Applications/Antigravity CLI 快捷面板.app"
  fi

  rm -rf "$PRIMARY_APP" "$DESKTOP_APP"
  if command -v osacompile >/dev/null 2>&1; then
    osacompile -o "$PRIMARY_APP" <<OSAEOF
do shell script "export PATH=\"\$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:\$PATH\"; \"$PY3\" \"$INSTALL_DIR/launch.py\" </dev/null >/dev/null 2>&1 &"
OSAEOF
    /usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier local.antigravity.cli.launcher" "$PRIMARY_APP/Contents/Info.plist" 2>/dev/null || \
      /usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string local.antigravity.cli.launcher" "$PRIMARY_APP/Contents/Info.plist"
    /usr/libexec/PlistBuddy -c "Set :CFBundleName Antigravity CLI 快捷面板" "$PRIMARY_APP/Contents/Info.plist" 2>/dev/null || \
      /usr/libexec/PlistBuddy -c "Add :CFBundleName string Antigravity CLI 快捷面板" "$PRIMARY_APP/Contents/Info.plist"
    /usr/libexec/PlistBuddy -c "Set :CFBundleDisplayName Antigravity CLI 快捷面板" "$PRIMARY_APP/Contents/Info.plist" 2>/dev/null || \
      /usr/libexec/PlistBuddy -c "Add :CFBundleDisplayName string Antigravity CLI 快捷面板" "$PRIMARY_APP/Contents/Info.plist"
    /usr/libexec/PlistBuddy -c "Add :LSUIElement bool true" "$PRIMARY_APP/Contents/Info.plist" 2>/dev/null || \
      /usr/libexec/PlistBuddy -c "Set :LSUIElement true" "$PRIMARY_APP/Contents/Info.plist"
    if [[ -f "$INSTALL_DIR/AppIcon.icns" ]]; then
      cp "$INSTALL_DIR/AppIcon.icns" "$PRIMARY_APP/Contents/Resources/applet.icns"
      /usr/libexec/PlistBuddy -c "Set :CFBundleIconFile applet" "$PRIMARY_APP/Contents/Info.plist" 2>/dev/null || \
        /usr/libexec/PlistBuddy -c "Add :CFBundleIconFile string applet" "$PRIMARY_APP/Contents/Info.plist"
    fi
    xattr -cr "$PRIMARY_APP" 2>/dev/null || true
    codesign --force --deep --sign - "$PRIMARY_APP" >/dev/null 2>&1 || true
  else
    mkdir -p "$PRIMARY_APP/Contents/MacOS"
    cat > "$PRIMARY_APP/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key>
  <string>Antigravity CLI 快捷面板</string>
  <key>CFBundleDisplayName</key>
  <string>Antigravity CLI 快捷面板</string>
  <key>CFBundleIdentifier</key>
  <string>local.antigravity.cli.launcher</string>
  <key>CFBundleVersion</key>
  <string>1.0</string>
  <key>CFBundleExecutable</key>
  <string>launcher</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>LSUIElement</key>
  <true/>
</dict>
</plist>
PLIST
    cat > "$PRIMARY_APP/Contents/MacOS/launcher" <<EOF
#!/usr/bin/env bash
export PATH="\$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:\$PATH"
exec "$PY3" "$INSTALL_DIR/launch.py"
EOF
    chmod +x "$PRIMARY_APP/Contents/MacOS/launcher"
  fi

  if [[ -d "$HOME/Desktop" ]]; then
    cp -R "$PRIMARY_APP" "$DESKTOP_APP"
    xattr -cr "$DESKTOP_APP" 2>/dev/null || true
  fi
  LSREG="/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister"
  if [[ -x "$LSREG" ]]; then
    "$LSREG" -f "$PRIMARY_APP" >/dev/null 2>&1 || true
    [[ -d "$DESKTOP_APP" ]] && "$LSREG" -f "$DESKTOP_APP" >/dev/null 2>&1 || true
  fi
  echo "  已创建 macOS 原生应用: $PRIMARY_APP"
  if [[ -d "$DESKTOP_APP" ]]; then
    echo "  并已在桌面同步快捷图标: $DESKTOP_APP（也可直接拖入程序坞使用）"
  fi
else
  APPS_DIR="$HOME/.local/share/applications"
  mkdir -p "$APPS_DIR"
  DESKTOP_FILE="$APPS_DIR/antigravity-cli-launcher.desktop"
  cat > "$DESKTOP_FILE" <<EOF
[Desktop Entry]
Type=Application
Name=Antigravity CLI 快捷面板
Comment=Antigravity CLI 图形化快捷启动面板
Exec=$PY3 $INSTALL_DIR/launch.py
Terminal=false
Categories=Development;Utility;
EOF
  chmod +x "$DESKTOP_FILE"
  if [[ -d "$HOME/Desktop" ]]; then
    cp "$DESKTOP_FILE" "$HOME/Desktop/Antigravity-CLI-快捷面板.desktop"
    chmod +x "$HOME/Desktop/Antigravity-CLI-快捷面板.desktop"
  fi
  echo "  已创建 Linux 桌面图标与应用菜单入口。"
fi

echo "[5/5] 检查可选增强配置 ..."
if [[ "$WITH_RULES" -eq 0 && -t 0 ]]; then
  read -r -p "  是否同时写入「简体中文 + 边做边汇报」全局规则并对齐 CLI 默认模型为 Orchestrator？(y/N): " ANS || true
  if [[ "${ANS:-}" =~ ^[Yy]$ ]]; then
    WITH_RULES=1
  fi
fi

if [[ "$WITH_RULES" -eq 1 && -f "$INSTALL_DIR/templates/GEMINI.md" ]]; then
  mkdir -p "$HOME/.gemini/antigravity-cli"
  RULE_DEST="$HOME/.gemini/GEMINI.md"
  if [[ -f "$RULE_DEST" ]]; then
    if ! grep -q "工作汇报规范" "$RULE_DEST"; then
      cp "$RULE_DEST" "${RULE_DEST}.bak"
      cat >> "$RULE_DEST" <<'RULEEOF'

# 工作汇报规范

- 动手前，用一句话说明接下来要做什么。
- 执行过程中，有新发现、需要换方向或遇到卡点时，及时同步一句当前判断和下一步。
RULEEOF
      echo "  已追加「工作汇报规范」到 $RULE_DEST（原文件已备份 .bak）"
    fi
  else
    cp "$INSTALL_DIR/templates/GEMINI.md" "$RULE_DEST"
    echo "  已写入全局规则: $RULE_DEST"
  fi

  SETTINGS_FILE="$HOME/.gemini/antigravity-cli/settings.json"
  if [[ -f "$SETTINGS_FILE" ]]; then
    cp "$SETTINGS_FILE" "${SETTINGS_FILE}.bak"
  fi
  "$PY3" - "$SETTINGS_FILE" <<'PYEOF'
import json, os, sys
path = sys.argv[1]
cfg = {}
if os.path.isfile(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            cfg = data
    except Exception:
        pass
cfg["model"] = "Orchestrator (Neon)"
cfg["orchestrator"] = {"planner": "Gemini Neon (High)", "executor": "Gemini Helium (High)"}
cfg["usageIndicators"] = ["context", "quota", "reset"]
cfg["notifications"] = True
with open(path, "w", encoding="utf-8") as f:
    json.dump(cfg, f, ensure_ascii=False, indent=2)
PYEOF
  echo "  已更新 CLI 默认配置为 Orchestrator (Neon): $SETTINGS_FILE"
fi

echo ""
echo "✅ 安装完成！双击桌面图标或在终端运行 agy-panel 即可打开。"
echo ""

if [[ "$NO_LAUNCH" -eq 0 ]]; then
  "$PY3" "$INSTALL_DIR/launch.py" >/dev/null 2>&1 &
fi
