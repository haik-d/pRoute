#!/usr/bin/env bash
# pRoute 一键复现: CPU, 纯 numpy, 约1分钟内。完整管线(布线标签)不在此脚本, 见 README 数据卡片。
set -euo pipefail
cd "$(dirname "$0")"
python3 -c "import numpy" 2>/dev/null || pip install --user numpy
echo "== 案例1 去规模消融 =="; python3 cases/case1_ablation.py
echo "== 案例2 共形与弃权 =="; python3 cases/case2_conformal.py
echo "== 案例3 triage 演示 =="; python3 cases/case3_triage_demo.py
echo "复现完成。期望: 密度0.620 旧0.760 结构0.812 U-Net0.701 增益+0.192"
