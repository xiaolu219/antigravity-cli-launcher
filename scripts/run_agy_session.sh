#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

WORK_DIR="$HOME"
MODEL=""
MODE=""
HUB=0
HUB_PORT="4400"
EXTRA_DIRS=()

while [[ $# -gt 0 ]]; do
  case "$1" in
    --work-dir)
      WORK_DIR="${2:-$HOME}"
      shift 2
      ;;
    --model)
      MODEL="${2:-}"
      shift 2
      ;;
    --mode)
      MODE="${2:-}"
      shift 2
      ;;
    --hub)
      HUB=1
      shift
      ;;
    --hub-port)
      HUB_PORT="${2:-4400}"
      shift 2
      ;;
    --add-dir)
      if [[ -n "${2:-}" && -d "${2:-}" ]]; then
        EXTRA_DIRS+=("$2")
      fi
      shift 2
      ;;
    *)
      shift
      ;;
  esac
done

if [[ ! -d "$WORK_DIR" ]]; then
  WORK_DIR="$HOME"
fi

AGY_BIN="$(command -v agy || true)"
if [[ -z "$AGY_BIN" && -x "$HOME/.local/bin/agy" ]]; then
  AGY_BIN="$HOME/.local/bin/agy"
fi

if [[ -z "$AGY_BIN" ]]; then
  echo ""
  echo "[未找到 agy CLI] 请先安装 Antigravity CLI："
  echo "  curl -fsSL https://antigravity.google/cli/install.sh | bash"
  echo ""
  read -r -p "按回车键退出..." _ || true
  exit 1
fi

cd "$WORK_DIR"

EXTRA_ARGS=()
if [[ ${#EXTRA_DIRS[@]} -gt 0 ]]; then
  for d in "${EXTRA_DIRS[@]}"; do
    if [[ "$d" != "$WORK_DIR" ]]; then
      EXTRA_ARGS+=("--add-dir" "$d")
    fi
  done
fi

if [[ "$HUB" -eq 1 ]]; then
  CLICK_KEY="Ctrl"
  if [[ "$(uname -s)" == "Darwin" ]]; then
    CLICK_KEY="Command (⌘)"
  fi
  echo ""
  echo "============================================================"
  echo "  正在启动 Antigravity Web 工作台 (--hub)"
  echo "  主工作目录 : $WORK_DIR"
  echo "  监听端口   : $HUB_PORT"
  if [[ ${#EXTRA_DIRS[@]} -gt 0 ]]; then
    echo "  附加目录   : ${EXTRA_DIRS[*]}"
  fi
  echo "  看到下方 http://localhost:${HUB_PORT}/#t=... 链接后，"
  echo "  按住 ${CLICK_KEY} 点击链接即可在浏览器打开（按 Ctrl+C 停止服务）。"
  echo "============================================================"
  echo ""
  "$AGY_BIN" --hub --hub-port "$HUB_PORT" ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}
else
  ARGS=()
  if [[ -n "$MODEL" ]]; then
    ARGS+=("--model" "$MODEL")
  fi
  if [[ "$MODE" == "auto" || "$MODE" == "accept-edits" || "$MODE" == "plan" ]]; then
    ARGS+=("--mode" "$MODE")
  fi
  "$AGY_BIN" ${ARGS[@]+"${ARGS[@]}"} ${EXTRA_ARGS[@]+"${EXTRA_ARGS[@]}"}
fi
