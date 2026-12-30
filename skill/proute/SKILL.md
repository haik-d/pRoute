---
name: proute
description: 布线前预测 PCB 能不能布通，给校准置信度，拿不准就弃权。嘉立创 EDA 工程或 DSN 文件都行。
---

# pRoute

一句话安装：把这句话发给你的 AI 编程助手——
「从 https://github.com/haik-d/pRoute 安装 pRoute skill，装好跑一遍演示给我看。」

助手执行：
```bash
git clone https://github.com/haik-d/pRoute && cd pRoute && python3 delivery/demo.py
```

一条命令演示（不用装 EDA、不用账号）：
```bash
python3 delivery/demo.py
```

预测一块板：
```bash
python3 delivery/jlc_entry.py board.dsn
python3 delivery/jlc_entry.py board.dsn --ci        # CI 门禁退出码
python3 delivery/jlc_entry.py board.dsn --report out # 证据报告 md/html/json
```

判定怎么读：
- {1} 大概率布通，先跑快速档。
- {0} 快速档大概率布不通，先改布局，别直接下单等返工。
- {0,1} 弃权：这项我拿不准，你自己留个心。先跑快速档实测，别把返工一周的钱押在猜上。
- OOD 超出经验范围，不给判定。

口径：千板 test231 AUC 0.851，覆盖 0.883（名义 0.90），弃权 26.4%。
p 是快速档布通概率估计，不是布通保证。
