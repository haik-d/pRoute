# pRoute（预测布线）

把蛋白质结构预测的形态带到 PCB 板级：布局进来，布通概率、拥塞热点、每器件置信度出去；基序锁定关键器件，集成采样生成多候选，硬指标自洽过滤，LLM 做风险解释、改板策略与迭代终止判断。参加嘉立创 EDA「AI 驱动硬件开发工具生态热身赛」（AI Agent 赛道），范围 20–60 器件、2 层板为主。

当前状态（2026-12-22）：原型验证阶段。集成生成、LLM 决策、EDA 写回闭环已在真实板/实机上跑通；拥塞预测 U-Net 第二版（PCBench 全量 1016 块折外）已明确打过 RUDY（Pearson 0.294 vs 0.147），但离 0.5 阈值还远；库存选型未做；置信度对齐与自洽过滤已在单板上测完（第 4、5 项，部分）。逐项数字见下面验收表，未达的明说未达。

## 目录

- `tests/` 3 个可运行案例（盲测折叠 / 预测+决策 mock / 异常处理），纯标准库，见 `tests/README.md`
- `experiments/` 原型代码：`ensemble_sampler.py` 集成采样、`self_consistency_filter.py` 全实布过滤与置信度对齐、`llm_decision.py` LLM 决策层、`schematic_baseline.py` / `candidate_benchmark.py` 原理图段表格模型、`dsn_features.py` + `train_layout_unet.py` 布局段 U-Net 第一版、`dsn_features_v2.py` + `train_layout_unet_v2.py` 第二版（PCBench 全量）、`eda_loop/` 嘉立创 EDA 实机闭环
- `notes/` 每步的实测报告（方法、数字、卡点、复现命令）
- `research/` 论文、数据集、比赛规则调研

## 目标验收表

阈值来自立项验收标准，实测数字来自 `notes/` 对应报告。

| # | 目标 | 阈值 | 当前实测 | 状态 |
|---|---|---|---|---|
| 1 | 网表解析与基序锁定 | 锁定 3 个关键器件，全部候选中位置朝向不变 | 真实板 4 个安装孔锁定、20 候选不变；案例 A 合成板同验 20/20 | ✅ 达标 |
| 2 | 预测段（拥塞图） | Pearson ≥0.5，热点 ROC-AUC ≥0.85 且优于 RUDY，单板推理 ≤2s | PCBench 全量过滤后 1016 块 4 折折外：U-Net Pearson 0.294、AUC 0.715，97.8% 的板赢 RUDY（0.147 / 0.615）；单板推理 16ms（8-TTA 137ms）达标。Pearson/AUC 离阈值仍远；32×32 粗网格 Pearson 0.471。见 `notes/布局段UNet第二版.md` | ❌ 未达 |
| 3 | 集成生成盲测 | 20 候选至少 1 个合法化后 DRC 0 违规，总线长中位 ≤人工 1.5 倍 | 真实板（40 器件）20/20 几何零违规，HPWL 中位 0.96× 人工；抽 3 候选 Freerouting 实布 3/3 布通，实布线长中位 1.44×。仅 1 块偏宽松通孔板，几何口径非嘉立创 DRC | ✅ 达标（单板） |
| 4 | 置信度校准 | 高置信组与人工距离显著小于低置信组，给可靠性图与 ECE，温度缩放后优于缩放前 | 对称对齐（D4＋等价器件交换）后位置标准差均值 15.2→13.8mm，置信度与到人工距离 Spearman −0.41→−0.55（p=0.0007）；高置信组到人工 16.2mm vs 低置信组 24.4mm（p=0.0012）；ECE 0.104（原始 0.168），可靠性表在报告内；温度缩放样本内 ECE 不降、留一法更差。单板 34 器件 | 🟡 部分 |
| 5 | 自洽过滤 | 过滤分数与实际布通率正相关并报系数，过滤后布通率高于未过滤 | 20 候选全实布（Freerouting 关优化器）20/20 布通，布通率无方差、相关系数测不了，过滤前后同为 100%；过滤分数与实布线长 Spearman：HPWL 0.86、组合分 0.82，组合分前 5 平均线长 521mm vs 未过滤 599mm（oracle 510mm）。需会布不通的密板补测布通率相关性 | 🟡 部分 |
| 6 | 库存感知选型 | 每位置 ≥3 个参数封装候选及打分理由，基础库优先 | 未做 | ❌ 未达 |
| 7 | 写回与复检 | 选定候选写回工程可打开，坐标一致，复跑 DRC 出报告 | 嘉立创 EDA 实机：决策驱动的 8 件写回，坐标回读一致，DRC Clearance 7→0，RUDY 峰 0.585→0.378；58 条 Connection Error 是全焊盘未布线，未做布线。写回的是决策局部移动，不是集成采样候选 | 🟡 部分 |
| 8 | 异常处理 | 锁定冲突、板框过小明确报错定位，给降级建议，无假成功 | 案例 C 三项全过（锁定重叠点名、过小板零违规候选为 0、异常预测 JSON 退出码 2）；决策层自测 18/18 | ✅ 达标 |
| 9 | LLM 决策闭环 | 模块识别、锁定建议、策略选择、终止判断均有日志，至少一家厂商样例验证附运行命令 | deepseek-flash 真实调用 3 次（真实板 local_move+continue、恶化变体 manual_review+escalate、EDA 闭环），决策日志 JSONL 留档；多厂商未验 | ✅ 达标 |

统计：达标 4（1、3、8、9），部分 3（4、5、7），未达 2（2、6）。

验收表外的一条已测结果：原理图段表格模型（PCBench 1156 块，Freerouting 2.5.0 标签）随机森林折外 AUC 0.842、ECE 0.028，去掉简单板后 AUC 0.766。见 `notes/候选模型基准.md`。

## 复现入口

```bash
git clone https://github.com/1303325800/pRoute.git && cd pRoute
python3 tests/case_a_blind_fold.py        # 案例 A，约 80 秒
python3 tests/case_b_predict_decide.py    # 案例 B，秒级，mock 不联网
python3 tests/case_c_exceptions.py        # 案例 C，约 15 秒
python3 experiments/llm_decision.py --self-test
```

安装步骤、各案例预期结果见 `tests/README.md`。各原型（真实板盲测、U-Net、表格模型、EDA 闭环）的复现命令在对应 `notes/` 报告末尾。

#嘉立创EDA AI生态热身赛
