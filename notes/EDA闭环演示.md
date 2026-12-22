# EDA 闭环演示：预测 → 建议 → 写回 → DRC（嘉立创 EDA 实机）

日期：2026-12-22。环境：HK 的 Windows 笔记本，嘉立创 EDA 专业版 V4.1.128.eafc08c8，HALF_OFFLINE，headless 会话操作，用户会话未动（结束时 session list 里 user 会话仍 alive）。新建测试工程 `pRoute-eda-loop-1797900826`（`Documents/LCEDA-Pro/projects/` 下），没碰 HK 现有工程。

结论先行：闭环四段全在实机跑通。24 器件原理图 Source 接口放置+43 条导线连线，原理图 DRC 0；`importChanges(undefined,true)` 导入 PCB 得 24 器件 15 网络；构造基线布局 PCB DRC 有 7 条 Clearance Error，RUDY 预测热点 severity 0.614；LLM 决策 1 次调用给出 local_move，点名正是挤在板心的 8 件；执行器按决策方向把 8 件写回空闲槽位，复跑 DRC Clearance 7→0，RUDY 峰值 0.585→0.378，HPWL 441.3→437.0mm。58 条 Connection Error 前后都在，那是 58 个焊盘全未布线，本轮没做布线，不装作布通了。

代码与记录：`experiments/eda_loop/`（`eda_loop.py` 本地预测/执行器，`stage1`–`stage16` 为实机阶段脚本原样留档，`prediction_input.json` / `decision_output.json` / `decision_log.jsonl` / `results.json`）。

## 板子

24 器件，全部系统库精确名命中：U1 NE555DR（C695838，SOP-8）、U2 AMS1117-3.3（C2891839，SOT-223）、Q1/Q2 2N7002（C727149，SOT-23）、R1–R6 0603WAF1002T5E 10k（C25804）、R7–R12 0603WAF1001T5E 1k（C21190）、C1–C8 CL10B104KB8NNNC 100nF（C1591）。15 网络、58 引脚全接：555 无稳态（DISCH/TIMING/CONT）+ 3.3V 稳压（VIN5V/VCC3V3/GND）+ 双 MOS 栅极驱动（OUT555/GATE1/GATE2/DRAIN1/DRAIN2）+ AUX1–4 RC 网络。板框没画，40×30mm 是演示坐标框，写明在预测输入里。

LED、排针、SS14 的搜索结果全是社区伪编号（C99 开头）或无命中，没用。器件只选精确名命中的，这条和 CLI 探路报告的警告一致。

## 每步耗时与结果

| 步骤 | 结果 | 耗时 |
|---|---|---|
| doctor / session list / mode query | connected，V4.1.128，HALF_OFFLINE | 0.79 / 0.82 / 0.81 s |
| open --headless + createProject(eprj3) | 工程 UUID 落盘 | 1.47 + 2.28 s |
| 器件搜索 10 词 | 首试全报库未初始化（冷启动），关空会话、开工程会话后重试全命中 | 1.04（失败）+ 3.87 s |
| open --path 工程 headless | 工程会话；openProject 返回 false（已打开，非错误） | 1.28 s |
| createSchematic | 多建出一张 Schematic2（Board1/Schematic1/P1/PCB1 本来就有），空图留着没删 | 2.12 s |
| Source add 24 器件 | 全 ok；坐标先用了 mil 量级（1500–9000），DRC 报 24 条 OBJECTOUTSIDESHEET | 7.70 s |
| Source update 24 器件 | 改到图页坐标（x 120–970，y 140–650，单位 10mil）；DRC 变 24 MISSDEVICE + 24 MISSFOOTPRINT + 2 CHECKFLOATPIN | 1.54 s |
| Source wire add 43 条 | 全 ok，58 引脚全接；悬空引脚清零，MISS* 仍在 | 1.57 s |
| importChanges 首试 | 返回 false，PCB 0 器件 | 5.82 s |
| 关会话重开 + openDocument/waitForDocumentReady/activateDocument | 原理图 DRC 0（MISS* 消失）；importChanges 返回 true，PCB 24 器件、15 网络与定义逐一对上 | 8.04 s |
| PCB 读回 + DRC | 58 Connection Error（全焊盘未布线），0 间距违规 | 1.42 s |
| 写构造基线布局 24 件 + DRC | 8 件（R5/R6/R7/R8/R11/C6/C7/C8）60mil 间距挤板心；DRC 7 Clearance + 58 Connection | 2.14 s |
| RUDY 预测（本地） | 热点 (22.97,14.22)mm severity 0.614，峰 0.585，代理概率 0.888 | <0.1 s |
| LLM 决策（DeepSeek flash，1 次） | local_move / medium 0.55 / continue；目标正是那 8 件 | 39.67 s |
| 写回 8 件 + DRC + 保存 | 坐标回读一致；Clearance 7→0，Connection 58 不变 | 1.93 s |
| 关 headless 会话 | 用户会话仍 alive；工程文件落盘（sch 489KB，pcb 213KB） | 0.86 s |

## 预测口径

RUDY 实算：128×96 网格，每网络在引脚包围盒内均匀摊密度，density = HPWL_net / bbox_area，再除以布线容量 5 tracks/mm（2 层、0.4mm 有效线距）归一化。引脚位置用器件中心近似（PCB 焊盘坐标 API 没给出来，`getState_Pads` 只有焊盘号和网络）。热点贪心取峰、间隔 ≥10 格，severity = peak/(peak+p99)。

布通概率 0.888 是未标定代理，公式与 LLM 决策层原型同：`1 − 2.5·frac(RUDY>0.35) − 0.5·frac(RUDY>0.20)`。置信度 0.35 手设低值。两条都在预测输入的 provenance 里明说，LLM 也确实拿它当了风险驱动第一条，拒绝把 0.888 当终止依据。

基线布局是构造的：16 件网格、8 件挤板心。它不是人工布局，也不是采样器输出。演示要证明的是闭环机制，不是生成质量，生成质量看集成采样原型那篇。

## 决策与执行

LLM 认出 4 个模块（timer_core / regulator_3v3 / dual_gate_drive / drain_aux_rc_network），锁定 U1/U2，soft_lock Q1/Q2/R12，策略 local_move 两组：R7/R8/C7/C8 向北散开，R5/R6/R11/C6 向南拉开，目标最近邻中心距 ≥2.5mm；否掉扩板/加层/重采样/直接布线的理由都引用了具体数字（rudy_mean 0.078、frac>0.35 仅 2.38%）。它还指出热点 4（只有 R3 一个邻近器件）多半是中心近似的伪影，不建议动 R3。这个判断是对的。

执行器是确定性的：按 LLM 的方向约束（北组 y≥15.25，南组 y≤12），在空闲网格位上做 HPWL 局部搜索选槽位，再 `pcb_PrimitiveComponent.modify` 写回并逐件回读。LLM 不产生坐标，这条和决策层原型的分工一致。

写回后同口径复算：RUDY 峰 0.585→0.378（−35%），severity 0.614→0.532，frac(RUDY>0.35) 2.38%→0.09%，代理概率 0.888→0.944，HPWL 441.3→437.0mm（−1.0%）。DRC 间距违规 7→0 是硬指标，代理概率涨了不算证据。

## 用量

DeepSeek `deepseek-flash` 真实调用 1 次（上限 5 次内）：prompt 4376 token（缓存命中 640），completion 7571（reasoning 3223），延迟 39.67s，校验零错误零修复。余额调用前后都是 ¥11.87，分位以下看不出来，只能报 token。

## 卡点与降级

1. **MISSDEVICE/MISSFOOTPRINT 假警报**。Source 写入后同一会话里原理图 DRC 报 24+24，importChanges 返回 false。关会话重开、openDocument + waitForDocumentReady + activateDocument 后 DRC 变 0、导入成功。判断是画布未激活/未一致时的陈旧状态，不是器件绑定真丢（Source get 里 Device/Footprint 属性都在）。以后 Source 批量写入后，导入前先重开或至少激活图页再等一致，别拿未激活状态的 DRC 当真。
2. **图页激活是硬前置**。重开后只 openDocument 不 activate，`sch_PrimitiveComponent.getAll` 直接报 DOCUMENT_NOT_ACTIVE。探路报告说 openDocument 后直接操作可用，那是图页已被前序操作激活的情况；冷会话必须走 open→waitForDocumentReady→activate 三步。
3. **原理图坐标单位**。图页坐标是 10mil 单位（A4 1170×825），不是 mil。按 mil 放器件全出图框。PCB 坐标是 mil，两边别混。
4. **createSchematic 多建一张图**。新工程打开后 Board1/Schematic1/P1/PCB1 已存在，再调 createSchematic 会多一张 Schematic2。先读工程树再决定建不建。
5. **器件搜索冷启动**。headless 会话刚开时 `lib_Device.search` 全报库未初始化，约数秒后恢复。搜索前先等或带重试。
6. **没做的**：板框、铺铜、自动布线、Gerber 导出都没碰。58 条 Connection Error 还在，LLM 建议的 verify_by_route（真实布线验证）是下一步，`pcb_Document.startAutoRouting` 未验证。布通概率仍是代理，闭环的终止判断现在只能靠 DRC 硬指标 + 代理，两者要分开报。

## 复现

本地预测与执行器槽位：

```bash
python3 experiments/eda_loop/eda_loop.py   # 基线/写回后 RUDY、HPWL, 生成 prediction_input.json
python3 experiments/llm_decision.py \
  --input experiments/eda_loop/prediction_input.json \
  --out experiments/eda_loop/decision_output.json \
  --log experiments/eda_loop/decision_log.jsonl \
  --transport muse-deepseek --model deepseek-flash
```

实机阶段脚本 `experiments/eda_loop/stage*.py` 是在 HK 电脑上经 IDLE 执行的原样记录，内含当次会话/工程 ID，换机器重跑要改 ID 和路径；顺序与每步意图见上表。工程留在 HK 电脑 `Documents/LCEDA-Pro/projects/pRoute-eda-loop-1797900826`。
