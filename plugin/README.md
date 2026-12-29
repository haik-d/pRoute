# pRoute 嘉立创EDA扩展 (插件形态)

#嘉立创EDA AI生态热身赛

> **数字口径更正（2026-12-29）**：DSN 解析漏读 rotate 子列表焊盘已修复，千板整套重算，插件权重/q/页脚已同步新口径（test231 AUC 0.851、A 档 0.828、覆盖 0.883/名义 0.90、弃权 26.4%、q=0.6879）；旧口径（AUC 0.839、覆盖 0.870、q=0.6734）整套停用。新权重已于 2026-12-29 实机复验：denbit 0.870 {1}、USB-C 0.138 {0}、样本 0.277 {0}（旧权重 0.355 弃权，翻判定）、starfish 0.142 弃权（OOD）；下文未注明新权重的实机 p 值为旧权重渲染事实。

在嘉立创EDA专业版 PCB 页点菜单「高级(A) -> pRoute -> 布线前预测」, 读当前板器件/焊盘/板框,
纯本地跑 44 结构特征 GBM, 弹窗出快速档布通概率、共形预测集、triage 建议和
RUDY 拥塞热图。不联网, 不改板。

## 构建与导入

```bash
node build.js        # 生成 build/dist/proute-predict_v0.2.0.eext
node test/test_plugin.js
```

导入: 嘉立创EDA专业版顶部菜单 高级 -> 扩展管理器 -> 导入, 选 .eext。
导入后打开 PCB 页, 菜单在「高级(A)」下拉最下面的 pRoute 子菜单
(布线前预测 / 关于 pRoute), 不是顶栏独立菜单 (2026-12-27 实机确认)。
扩展 UUID 必须是 32 位十六进制无连字符, 带连字符报「扩展的 UUID 不符合规范」。

## 实现

- `src/predict.js`: 44 结构特征 + GBM 推理, 与 `delivery/struct_features.py`
  同口径移植。样本板 p=0.0672 {0} 对齐 Python CLI 的 0.067 (千板重算版)。
- `src/model.js`: 由 `delivery/data/gbm_struct_model.json` 生成 (build.js 同步),
  千板版: 冻结 1000 板, 957 板有双档标签, 921 板可用, train462/cal228/test231
  谱系分组三拆分; test231 AUC 0.851 (A 档 0.828), 严格 split conformal
  q=0.6879, test 覆盖 0.883 (20 次重复中位 0.897), 弃权 26.4%;
  OOD 参考分布仍为 247 板 (明标), OOD 强制弃权, 规则特征辅助标记。
  同集手写三特征规则旧对照随旧特征停用, 待重算, 不宣称显著胜过。
- `src/index.js`: 扩展入口。`pcb_PrimitiveComponent.getAll()` 读器件,
  `getAllPins()` 读焊盘坐标与网络, `pcb_PrimitivePolyline.getAll('', 11)`
  读板框 (layer 11 = BOARD_OUTLINE), `pcb_Layer.getAllLayers()` 数铜层。
  结果经 `sys_Storage` 传给 `iframe/index.html` 画拥塞热图,
  iframe 打不开时回退 `sys_Dialog.showInformationMessage` 纯文本。
  API 依据官方扩展文档 prodocs.lceda.cn (如何开始 / API 参考), 多为 BETA。
- 器件密度 bbox 用焊盘包围盒近似, 与 Python .eprj3 路径同口径;
  DSN 路径用 footprint outline, devdens 特征略有差。

## 已验证 / 未验证

已验证 (2026-12-27 真实嘉立创 EDA 专业版 V4.1.128, HK 电脑):
.eext 导入成功并出现在已安装列表; 「高级(A)」下拉 pRoute 子菜单两项可点,
「关于 pRoute」弹窗正常; 真实板 (工程 pRoute-eda-loop, PCB1, 24 器件/
58 焊盘/2 铜层) 点布线前预测出 iframe 结果 p=0.660、预测集 {0,1} 弃权、
热点约 (14.2mm, 21.7mm), 页脚千板口径无误; 未读到设计规则时明标。
本机 node: 特征等价、样本板 p 对齐、mock eda 全链路、空板报错、打包结构。

实机发现并已修:
- 拥塞热图空白: RUDY 典型值远低于 cap, 按 cap 分档整图同色。已改按本板
  峰值相对分档 (0 值留白), 保板框长宽比; 2026-12-27 V4.1.140 实机复验
  真实板 p=0.660 四档色可见。焊盘点/热点十字实机仍为 0 个: 根因是实机
  未读到板框时 predict 用焊盘包围盒算 rudy64, iframe 却退回 0..1 图幅,
  焊盘/热点全被过滤。已改 predict 传 extent、iframe 按 extent 绘图
  (旧结果用焊盘+热点并集兜底), 并压热图高度/边距防页脚切边;
  node 回归测试过, 待实机截图复验。
- 合成样本工程打开黑屏: 手写极简记录缺 CANVAS/META/NET 与完整字段。
  已以官方空白 PCB 模板为底重建 (delivery/examples/pcb_blank_template.epcb2,
  源自 easyeda-eprj3-skill MIT), 官方 validate-source 校验 0 error;
  解析 24 器件/192 焊盘, 单焊盘单网旧权重 p=0.378 {0,1}; 2026-12-27 V4.1.140
  实机打开正常, 插件旧权重 p=0.355 {0,1} (live primitives 与文件解析口径小差)。
  新权重本地单网口径 p=0.333 {0,1}, 实机 p=0.277 {0} 翻判定。

弹窗 UI 为 A 区间轴版 (2026-12-27 HK 选定): 判定句先行, 0-1 概率轴上
赭色带为弃权区 (0.31-0.69, q=0.6879), p 点随四态变色 (倾向布通蓝/
倾向布不通砖红/不确定弃权赭/OOD 灰空心)。热图 2026-12-28 改 A 深底版
(HK 参考真实拥塞图深底与四档图例排法选定; 四档是相对峰值的拥堵分档,
没有校准, 不借 pLDDT 的置信度语义): 白弹窗嵌深色板面区, inferno
连续色阶低值压暗、热区发光, 器件框 (焊盘包围盒近似) 与位号垫底,
四档图例 (<25%/25-50%/50-75%/>75% 峰值); 图注明标相对峰值分档未校准、
显示平滑数值未改。数据链与 p 不变。2026-12-28 V4.1.140 实机复验:
导入更新成功, 真实板 p=0.660 {0,1} 不变, 深底热图/器件框/四档图例/
图注计数正常, 页脚不切边。
2026-12-27 V4.1.140 实机导入截图确认旧版渲染正常 (真实板 p=0.660)。

未验证: ExternalApi annotate/recheck 在真实 EDA 内被其他扩展调用;
真实板 p 与 CLI .eprj3 路径同板对照; 设计规则读取 (实机未读到, 已明标)。
演示板两块都弃权 (真实板 p=0.660 {0,1}, 样本 p=0.355 {0,1}), 照实呈现;
样本旧权重实机 0.355 与文件解析 0.378 有数值差, 判定一致; 新权重实机 0.277 {0}。
logo 已换 A 版区间走线正式图 (512x512)。

样本说明: `test/sample_board.json` 为合成样本板, 同一焊盘挂多网,
故带 nets 成员表; 真实板焊盘单网, mock 测试单网口径 p 与多网口径
0.0672 的差来自样本构造, 不是移植误差。

## 质检层 ExternalApi 与输出契约
`src/qc.js` 与 delivery/qc_agent.py 同 schema `proute-qc/1`:
加载即 `eda.sys_ExternalApi.register('proute','annotate'/'recheck',...)`,
画板 AI/其他扩展/runApi 调 `external.proute.annotate(opts)` 拿
findings+verdict, 改完 `external.proute.recheck(prev, opts)` 复检。
mock 注册测试通; 插件本体已实机导入验证, ExternalApi 真实调用未验。

输出契约: 每份标注带 `contract` 字段 (contract_version=1): p 定义
(FreeRouting 快速档布通概率, 非嘉立创保证)、verdict 枚举
pass/revise/abstain、findings 必备字段 id/severity/kind/detail/action、
已校准字段 (p_fast_success/conformal_set) 与未校准字段 (热点/rule_score)、
abstain 语义 (弃权时 p 仅供参考, 不得据此放行/否决)。顶层另有
`mode`/`abstain` 布尔, 调用方按契约解析。

规则模式开关 `opts.mode`:
- `model` (默认): GBM + 共形, p 已校准。
- `rule`: 三特征手写规则 (pindens_smooth_peak/cut19_ratio_mean/
  rudy_overflow_frac_pos 等权, test231 AUC 0.807), 输出 `rule_score`
  未校准分数 (非概率), p/conformal_set 为 null, 分数 >=0.66 pass /
  <=0.33 revise / 中间 abstain。组合事后选定有选择偏差, 只作轻量兜底。
- `both`: 模型判定为准, 附 rule_score 与 rule_agreement,
  两者反向时出 rule_disagree finding。
CLI 同开关: `qc_agent.py annotate <板> --mode rule|both`。
