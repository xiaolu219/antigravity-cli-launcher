#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
bash ./install.sh
echo ""
read -r -p "按回车键关闭此窗口..." _ || true
