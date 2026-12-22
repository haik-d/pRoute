# pRoute 可运行测试案例

三个案例对应立项验收的盲测折叠、预测+决策、异常处理。全部纯 Python
标准库，不装包、不联网、不调用真 LLM，克隆仓库即可跑。

## 安装

```bash
git clone https://github.com/1303325800/pRoute.git
cd pRoute
python3 --version   # 需要 >= 3.10，开发环境 3.12.3
```

无第三方依赖。案例 A/C 用的板子在 `tests/board_fixture.py` 里用代码
构造（24 器件、2 层、44×36mm，4 个安装孔锁定）：PCBench 真实板只作
评测不分发，所以入仓案例用自建合成板；真实板盲测结果见
`notes/集成采样原型.md`。合成板器件面积占板面约 24%，偏宽松，
HPWL 比值不能和真实板直接比，案例 A 验的是机制和断言。

## 案例 A：盲测折叠

```bash
python3 tests/case_a_blind_fold.py   # 约 80 秒
```

集成采样生成 20 个候选（种子 0–19），生成过程不读可动器件的人工
坐标。断言：至少 1 个候选几何违规为 0、HPWL 中位数 ≤ 人工 1.5 倍、
锁定件在全部候选中不动。「违规」是几何近似检查（同面包围盒间距
≥0.2mm 且不出板框），不是嘉立创/KiCad DRC。

预期结果（2026-12-22 实测，退出码 0）：

```
human_hpwl_mm: 439.8
zero_violation_candidates: 20 / 20
hpwl_median_mm: 281.4  (0.64x human)
locked_unmoved_all: true
CASE A PASS
```

真实板对照（PCBench prog-cc-100mA，40 器件）：20/20 零违规，
HPWL 中位 0.96× 人工，抽 3 个候选 Freerouting 实布 3/3 布通，
但实布线长中位 1.44× 人工。见 `notes/集成采样原型.md`。

## 案例 B：预测 + 决策（mock，不真调 LLM）

```bash
python3 tests/case_b_predict_decide.py            # 秒级
python3 experiments/llm_decision.py --self-test   # 18 项校验/修复/降级自测
```

构造基线布局（24 器件，8 件挤板心）→ RUDY 拥塞预测（128×96 网格
实算）→ 预测 JSON（布通概率是未标定代理，provenance 里明说）→
决策层校验 + mock 决策。另读 `experiments/archive/metrics.json`
核对原理图段表格模型基准（随机森林，PCBench 1156 块折外评估）。

预期结果（2026-12-22 实测，退出码 0）：

```
baseline HPWL 441.3 mm
hotspots: 5, worst severity 0.614 at (22.97, 14.22)mm
routability proxy 0.888 (uncalibrated), confidence 0.35
mock decision: strategy=local_move risk=medium iteration=continue degraded=False
tabular benchmark: selected=random_forest OOF AUC=0.842 ECE=0.028 AUC non-Tier-A=0.766
CASE B PASS
self-test: 18 passed, 0 failed
```

真 LLM 调用证据不在本案例里：deepseek-flash 真实调用 3 次
（真实板决策、构造恶化变体、EDA 闭环），日志与用量见
`notes/LLM决策层原型.md`、`notes/EDA闭环演示.md`。自备 key 复现：

```bash
DEEPSEEK_API_KEY=... python3 experiments/llm_decision.py \
  --input experiments/llm_decision_sample_input.json --transport env
```

## 案例 C：异常处理

```bash
python3 tests/case_c_exceptions.py   # 约 15 秒
```

三种异常都必须明确报错定位、不输出假成功：

1. 锁定冲突：两个锁定安装孔重叠，几何检查点名 `H1-H2:clearance`。
2. 板框过小：24 器件塞进 20×15mm（器件面积 128% 板面），3 个候选
   违规数 21/34/24，零违规候选为 0，报失败并给降级建议
   （扩板或减器件）。
3. 异常输入：布通概率 1.7、热点 x=999 出板，决策层在调用 LLM 前
   拒绝，退出码 2，日志记 `input_rejected`。

预期结果（2026-12-22 实测，退出码 0）：三项全过，末行 `CASE C PASS`。

#嘉立创EDA AI生态热身赛
