# pRoute 嘉立创EDA扩展 (插件形态)

#嘉立创EDA AI生态热身赛

在嘉立创EDA专业版 PCB 页点菜单「pRoute -> 布线前预测」, 读当前板器件/焊盘/板框,
纯本地跑 44 结构特征 GBM, 弹窗出快速档布通概率、共形预测集、triage 建议和
RUDY 拥塞热图。不联网, 不改板。

## 构建与导入

```bash
node build.js        # 生成 build/dist/proute-predict_v0.1.0.eext
node test/test_plugin.js
```

导入: 嘉立创EDA专业版 V3 顶部菜单 高级 -> 扩展管理器 -> 导入, 选 .eext
(V2: 设置 -> 扩展 -> 扩展管理器 -> 导入扩展)。导入后打开 PCB 页,
顶部菜单出现 pRoute。

## 实现

- `src/predict.js`: 44 结构特征 + GBM 推理, 与 `delivery/struct_features.py`
  同口径移植。样本板 44 特征与 Python 逐项一致 (差 <1e-6 相对),
  p=0.0468 对齐 CLI `jlc_entry.py examples/sample.eprj3` 的 0.047。
- `src/model.js`: 由 `delivery/data/gbm_struct_model.json` 生成 (build.js 同步),
  247 板训练 OOF AUC 0.812, 共形 q=0.716，测试覆盖 0.911，Mondrian 0.894；OOD 强制弃权，规则特征辅助标记。
- `src/index.js`: 扩展入口。`pcb_PrimitiveComponent.getAll()` 读器件,
  `getAllPins()` 读焊盘坐标与网络, `pcb_PrimitivePolyline.getAll('', 11)`
  读板框 (layer 11 = BOARD_OUTLINE), `pcb_Layer.getAllLayers()` 数铜层。
  结果经 `sys_Storage` 传给 `iframe/index.html` 画拥塞热图,
  iframe 打不开时回退 `sys_Dialog.showInformationMessage` 纯文本。
  API 依据官方扩展文档 prodocs.lceda.cn (如何开始 / API 参考), 多为 BETA。
- 器件密度 bbox 用焊盘包围盒近似, 与 Python .eprj3 路径同口径;
  DSN 路径用 footprint outline, devdens 特征略有差。

## 已验证 / 未验证

已验证 (本机 node): 特征等价、样本板 p 对齐、mock eda 全链路
(collect -> predict -> storage -> iframe 参数)、空板报错、.eext 打包结构。

未验证 (需在 HK 电脑真实 EDA 里做): .eext 导入是否被接受 (本包为手工 zip,
非官方 SDK `npm run build` 产物; 导入失败走
`npx github:easyeda/easyeda-api-sdk` 官方脚手架把 src/ 拷进去重打),
菜单 registerFn 绑定、焊盘 getState_Net/PadNumber 字段名 (代码已做多名回退),
真实板 p 与 CLI .eprj3 路径对照。logo 为 1x1 占位图, 发布前换正式图。

样本说明: `test/sample_board.json` 为合成样本板, 同一焊盘挂多网,
故带 nets 成员表; 真实板焊盘单网, mock 测试 p=0.2797 与多网口径
0.0468 的差来自样本构造, 不是移植误差。

## 质检层 ExternalApi
`src/qc.js` 与 delivery/qc_agent.py 同 schema `proute-qc/1`:
加载即 `eda.sys_ExternalApi.register('proute','annotate'/'recheck',...)`,
画板 AI/其他扩展/runApi 调 `external.proute.annotate()` 拿
findings+verdict, 改完 `external.proute.recheck(prev)` 复检。
mock 注册测试通; 真实 EDA 导入未验。
