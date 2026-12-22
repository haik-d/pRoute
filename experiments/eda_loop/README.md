# EDA 闭环演示（2026-12-22 实机）

嘉立创 EDA 专业版 V4.1.128 headless 会话里跑通：新建测试工程
`pRoute-eda-loop-1797900826`，24 器件 / 15 网络原理图 Source 接口放置连线，
importChanges 导入 PCB，构造基线布局 → RUDY 预测 → LLM 决策（1 次）→
执行器写回 8 件坐标 → DRC 复跑 Clearance 7→0。

完整记录见 `notes/EDA闭环演示.md`。文件：

- `eda_loop.py`：基线/槽位定义、RUDY 预测、HPWL、预测输入生成（本地可复现）
- `prediction_input.json` / `decision_output.json` / `decision_log.jsonl`：决策层输入输出与日志
- `results.json`：前后指标与每步耗时汇总
- `nets.json` / `pcb_ids.json`：网络定义与当次 PCB 图元 ID
- `stage1`–`stage16`：实机阶段脚本原样留档（内含当次会话/工程 ID 与 HK 电脑路径，
  在该机 IDLE 中执行；换机重跑需改 ID）
