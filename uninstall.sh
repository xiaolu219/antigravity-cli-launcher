#!/usr/bin/env bash
set -euo pipefail

REMOVE_PRESETS=0
if [[ "${1:-}" == "--remove-presets" ]]; then
  REMOVE_PRESETS=1
fi

echo ""
echo "正在卸载 Antigravity CLI 快捷面板 ..."

curl -fsS -X POST -H "Content-Type: application/json" -d '{}' http://127.0.0.1:18440/api/shutdown >/dev/null 2>&1 || true
sleep 0.4

rm -f "$HOME/.local/bin/agy-panel"
rm -rf "$HOME/Desktop/Antigravity CLI 快捷面板.app"
rm -rf "/Applications/Antigravity CLI 快捷面板.app" 2>/dev/null || true
rm -rf "$HOME/Applications/Antigravity CLI 快捷面板.app" 2>/dev/null || true
rm -f "$HOME/Desktop/Antigravity-CLI-快捷面板.desktop"
rm -f "$HOME/.local/share/applications/antigravity-cli-launcher.desktop"

INSTALL_DIR="$HOME/.local/share/antigravity-cli-launcher"
if [[ -d "$INSTALL_DIR" ]]; then
  if [[ "$REMOVE_PRESETS" -eq 1 ]]; then
    rm -rf "$INSTALL_DIR"
    echo "  已彻底删除目录: $INSTALL_DIR"
  else
    find "$INSTALL_DIR" -mindepth 1 -maxdepth 1 ! -name 'presets.json' -exec rm -rf {} +
    echo "  已移除程序文件，保留了你的自定义预设: $INSTALL_DIR/presets.json"
  fi
fi

echo "✅ 卸载完成（未卸载官方 agy CLI 本体）。"
echo ""
