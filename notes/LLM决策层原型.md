# LLM 决策层原型：预测数字到改板动作之间那一层

日期：2026-12-22。问题：预测段输出布通概率、拥塞热点、置信度之后，谁来认模块、定锁定、分风险、选改板策略、判迭代终止？

结论先行：原型跑通，真实板一块、真实 LLM 调用 2 次。第一块板上它拒绝拿未标定的代理概率 0.93 当终止依据，给了 local_move + continue；构造的恶化变体上它抓到输入统计自相矛盾，给了 manual_review + escalate。决策随输入变，且两次都引用了具体位号、网络和数字。本地校验 18 项自测全过。

代码：`experiments/llm_decision.py`。样例输入 `experiments/llm_decision_sample_input.json`，样例决策 `experiments/llm_decision_sample_output.json`，决策日志 `experiments/llm_decision_log.jsonl`。

## 这一层为什么不能去掉

预测段给的是数字：概率 0.93、热点 5 个、置信度 0.576。数字本身不包含下面这些判断，采样器和布线器也不会做：

- 哪几个器件是一个功能模块。样例里 LLM 从网表认出 IC1+P4+U2 是串口/SPI 接口、U3 跨 +V/−V 是运放级、Q1+电阻簇是功率输出级、P1/P2+D1/D2 是输入保护。锁定和重排的单位是模块，不是单个器件。
- 哪个器件不能动。安装孔是输入硬锁定；P1–P4 是对外接口、Q1/U1 是 TO-220 功率件，LLM 建议 soft_lock 并给了理由。预测图上没有这个信息。
- 数字可不可信。0.93 是构造代理、预测器在这块板上 Pearson 只有 0.068。LLM 因此把风险压在 medium 而不是 low，策略里加了布线实测验证，终止判断拒绝 stop。规则系统要写死多少阈值才能覆盖这种来源判断，每换一种预测器就得重写。
- 这一轮停不停。第 0 轮采样、第 1 轮布线抽查的历史只有放在上下文里读，才能判 continue 还是 escalate。

反过来，这一层不许碰几何：不产生坐标，只选策略、定锁定、判终止。坐标仍归采样器和布线器。LLM 输出里的动作是给执行段的指令（动哪几个位号、往哪个方向疏散），执行段落坐标后还要过几何检查和布线验证。

## 设计

一次调用做五件事：模块识别、锁定建议、风险分级、改板策略选择、迭代终止判断。没有拆成五次调用。理由是五件事互相咬合：风险分级影响策略，模块识别影响锁定，拆开会让每一步看不到其他步的理由，还多花四倍调用。代价是单次输出长（见用量），以后若要并行或分级模型再拆。

接口是 OpenAI 兼容 chat/completions，纯标准库，两种传输：

- `env`（默认）：base_url + 环境变量 key，任何兼容服务可接，公开复现走这条。
- `muse-deepseek`：本机连接器代理注入凭据，key 不进进程。只在本机可用，报告里的实测走这条。

本地代码只做不该交给 LLM 的三件事：

1. 输入校验。概率越界、NaN、位号重复、热点出板、锁定件不存在、拥塞统计不单调，调用前拦下，不花钱。校验失败退出码 2，日志记 `input_rejected`。
2. 输出校验与修复。位号必须存在于输入，未知的剔除并记修复日志；枚举非法算硬错误，带错误信息让 LLM 修一次；硬锁定件被建议移动时从动作目标里剔除；LLM 漏列的硬锁定件本地补齐。再不合格走确定性降级：`manual_review` + `escalate` + `degraded=true`，不装作有判断。
3. 决策日志。JSONL，每事件一行：输入哈希、原始回复全文、用量、校验错误与修复、最终策略。之后复盘任何一轮，能看到当时输入是什么、LLM 原话是什么、本地改了什么。

系统提示的硬规则里有两条是这次实测真正起作用的：只能引用输入存在的位号；置信度低或字段是构造代理时风险不能评 low、策略要留验证手段。

## 样例输入：真实板，代理字段明说

板：PCBench 的 prog-cc-100mA_prog-cc-100mA，2 层，49.53×49.53mm，40 器件，24 网络，人工摆位。选它是因为集成采样原型已经在这块板上跑过 20 候选和布线抽查，迭代历史是实测的。

字段来源分三类，输入 JSON 的 `provenance` 块里逐条写了，LLM 也读到了：

| 类别 | 内容 |
|---|---|
| 真实 | 板几何、器件、封装、坐标、网表（`unrouted.dsn` 经 `dsn_features.py` 解析）；迭代历史（集成采样 20 候选 HPWL 中位 0.96× 人工、Freerouting 抽查 3/3 布通但线长 1.44×）；IC1/P1/P2 的一致性置信度 0.316/0.076/0.076 |
| 实算 | 5 个拥塞热点：RUDY 通道（ch2+ch3）128×128 图上贪心取峰，峰间隔 ≥10 格，severity = peak/(peak+p99)；拥塞统计同图 |
| 构造代理 | 布通概率 0.93：没有布通概率预测头，公式 `1−2.5·frac(RUDY>0.35)−0.5·frac(RUDY>0.20)`，未标定。置信度 0.576：直接等于这块板 U-Net 折外热点 AUC，未标定；同板 Pearson 0.068 |

热点实算结果：最重一处在 (27.16, 4.79)mm，severity 0.777，RUDY 峰 1.241，是 p99（0.355）的 3.5 倍，旁边是 R9/R5/R11/R6/Q1/C10。顶部 P1/P2 附近两处 severity 0.674。全局 RUDY 均值 0.066，超过 0.35 的格只占 1.5%。拥塞是局部尖峰，不是全局性的。这个结构决定了后面策略选择的走向。

## 实测一：真实板，local_move + continue

DeepSeek `deepseek-flash`，1 次调用成功，校验零错误零修复，延迟 28.5 秒。决策要点：

- 模块 6 个，置信度 0.35–0.45（机械/丝印那个 0.95）。低置信度是对的：只有网表和封装名，认功能本来就该留余地。它认出的链路和网表对得上，例如 IC1 的 TX/RX 接 P4、CS/SCK/SDO 接 U2；U3 跨 +V/−V；Out 网络汇到 P3。
- 锁定：4 个安装孔 lock；P1–P4、IC1、Q1、U1 soft_lock。理由引用了接口属性、热点位置和一致性置信度（P1/P2 只有 0.076）。
- 风险 medium，0.52。驱动因素第一条就是预测源不可信：0.93 是构造代理、Pearson 0.068。同时指出全局拥塞低，不支撑加层。
- 策略 local_move：只疏散热点 #0 的电阻簇（R5/R6/R9/R11 现 x 坐标全同为 27.3，建议错开），不动 Q1 和安装孔；附带在人工摆位上跑一次 Freerouting 基线，把代理概率换成实测。被否的备选逐个给了理由：increase_layers（拥塞格只占 1.5%、2 层已实测布通）、enlarge_board（会破坏安装孔机械结构）、rerun_ensemble（采样一致性差、再采样只会再产高代价候选）、accept_and_route（0.93 未标定）、manual_review（信息够给具体动作）。
- 迭代 continue。终止条件三条只名义满足一条半：概率达标但来源是代理，布线验证验的是候选板不是人工摆位。下一轮只改一处，并写了升级条件：P1/P2 区域 severity 仍 >0.65 且布线出现未布通，下一轮 escalate。

我原本预期它会 accept_and_route + stop。它没有，理由站得住：拿未标定代理当终止依据正是闭环最容易自欺的地方。这一条是这次实测最有价值的输出。

它还抓到两个输入数据问题，写进了 uncertainties：Q1/U1 的 pin_count=1 与网表里 Q1-1/2/3、U1-1/2/3 不一致；G*** 两个 logo 同坐标重叠。查实第一个是 `dsn_features.py` 的解析 bug：TO-220 封装的 pin 带 rotate 子表，解析把 `['rotate', '90']` 当成了 pin_id。引脚密度通道在这类封装上是错的，布局段要修，不在这次范围。

## 实测二：构造恶化变体，manual_review + escalate

同一块板，构造变体：布通概率改 0.31、置信度 0.82、热点 severity +0.25、迭代到第 5 轮且第 3/4 轮无改善。明说这是构造场景，不是实测。

结果 manual_review + escalate，风险 high 0.72。关键是它抓到了我构造时留下的矛盾：frac(RUDY>0.35) 被我改成 0.19，却大于 frac(RUDY>0.20) 的 0.0625，高阈值占比不可能大于低阈值；置信度 0.82 与 provenance 里写的 0.576 对不上；代理概率 0.31 与第 1 轮实测 3/3 布通冲突。它的判断是先人工评审加布线实测打破僵局，不盲目动几何，也不选加层。

这个矛盾现在也进了本地输入校验（拥塞统计单调性），能确定性查的不只靠 LLM 临场发现。自测因此从 17 项变 18 项。

## 决策日志样例

`experiments/llm_decision_log.jsonl`，实测一的四行（原始回复全文在第二行，这里截断）：

```json
{"ts": "2026-12-22T00:38:...", "event": "input", "board_id": "prog-cc-100mA_prog-cc-100mA", "input_sha256": "072ee490...", "routability": 0.93, "confidence": 0.576, "hotspots": 5}
{"ts": "...", "event": "llm_reply", "attempt": 0, "model": "deepseek-flash", "usage": {"prompt_tokens": 6681, "completion_tokens": 7310, "total_tokens": 13991, ...}, "latency_s": 28.476, "finish_reason": "stop", "raw_content": "{...11383 chars...}"}
{"ts": "...", "event": "validation", "attempt": 0, "errors": [], "repairs": []}
{"ts": "...", "event": "decision", "degraded": false, "strategy": "local_move", "risk": "medium", "iteration": "continue"}
```

异常输入走 CLI 的日志：

```json
{"ts": "...", "event": "input_rejected", "errors": ["prediction.routability_probability: must be in [0,1], got 1.7", "hotspot[0].x_mm=999 outside board width 49.53"]}
```

## 异常输入与降级测试

`python3 experiments/llm_decision.py --self-test`，不调用 LLM，18/18 过：

- 输入拒绝 10 项：概率 >1、NaN 置信度、缺 prediction、空器件表、位号重复、热点出板、锁定件不存在、热点邻近位号不存在、逐器件置信度为负、拥塞统计不单调。另加合法输入放行 1 项。
- mock 修复路径：LLM 编造位号 ZZ9 被剔除；硬锁定件 P1 被建议 free 被强制改 lock；漏列的硬锁定件 H1 本地补齐；移动动作里的硬锁定件 H1 被剔除、其余目标保留。
- mock 非 JSON 回复：带错误信息重试一次后成功。
- mock 持续胡言：两次不合格后降级为 manual_review + escalate，`degraded=true`。

## 用量

真实调用 2 次（上限 10 次内）。模型 `deepseek-flash`。

| 调用 | prompt tokens | completion tokens | 其中 reasoning | 延迟 |
|---|---:|---:|---:|---:|
| 实测一（真实板） | 6681 | 7310 | 1561 | 28.5s |
| 实测二（构造变体） | 6810（缓存命中 5248） | 11231 | 5888 | 45.4s |

余额：调用前 ¥11.95，两次调用后 ¥11.95。余额接口只报到分，这两次的花费在分位以下看不出来，只能报 token 数。单次决策约 1.4–1.8 万 token、半分钟量级。闭环每轮一次调用这个量级可以接受；若以后每候选都调用，20 候选就是 20 次，需要先用硬指标过滤到个位数再进决策层。

## 卡点与下一步

1. 布通概率和置信度还是代理。决策层已经会质疑代理，但闭环要成立，预测段得给出真概率和标定过的置信度，否则每轮决策都在为输入不可信打补丁。顺序上先补布通概率头（标签可用 Freerouting 批量结果），再谈决策质量评估。
2. 决策质量没有评分办法。这次只能人工读：模块认得对不对、策略合不合理。下一步要攒决策日志加后续实测结果（改完布线成没成），才能算决策命中率。现在日志格式已经留了输入哈希和原始回复，缺的是执行结果回填。
3. 输出长、延迟高。completion 7k–11k token，大半是逐热点评估和备选否决理由。证据要求是故意的，砍掉就没法复盘；但可以把热点评估限制在 severity 前三、备选只否最接近的两个，预计能省三分之一。没实测，先不动。
4. `dsn_features.py` 的 TO-220 引脚解析 bug（rotate 子表当 pin_id）会影响引脚密度通道和本层的 pin_count。布局段修，修完样例输入要重新生成。
5. 动作执行段不存在。决策说「R5/R6/R9/R11 x 向错开 ≥1.5mm」，谁把这句话变成坐标、过几何检查、送布线，还没接。下一步把 local_move 动作接进集成采样器的合法化流程，跑一轮完整闭环：预测 → 决策 → 执行 → 布线验证 → 结果回填日志。

## 复现

```bash
python3 experiments/llm_decision.py --self-test
# 真实调用 (本机连接器):
python3 experiments/llm_decision.py \
  --input experiments/llm_decision_sample_input.json \
  --out experiments/llm_decision_sample_output.json \
  --log experiments/llm_decision_log.jsonl \
  --transport muse-deepseek --model deepseek-flash
# 公开复现 (自备 key):
DEEPSEEK_API_KEY=... python3 experiments/llm_decision.py \
  --input experiments/llm_decision_sample_input.json --transport env
```
