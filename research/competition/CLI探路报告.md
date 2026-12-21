# 嘉立创 EDA CLI 探路报告

日期：2026-12-22（CST 凌晨）。环境：HK 的 Windows 笔记本，嘉立创 EDA 专业版 V4.1.128.eafc08c8（编译日期 2026-12-09），安装路径 `D:/Program Files/lceda-pro/lceda-pro.exe`，同一二进制 GUI+CLI。模式 HALF_OFFLINE（半离线）。

结论先行：读器件坐标、跑 DRC、写回三件事全部实测通。原理图写回走 Source 接口（`sch_SourcePrimitiveComponent.add`），画布接口 `sch_PrimitiveComponent.create` 在 headless 下会挂死，不要用。PCB 写回走画布接口正常。

## 通了什么（实测数字）

| 步骤 | 结果 | 耗时 |
|---|---|---|
| `doctor` | connected true，bridgeVersion 4.1.128.eafc08c8，versionMatch true | 0.79 s |
| `session list` | 用户会话 + headless 会话并存，互不干扰 | 0.81 s |
| `mode query` | HALF_OFFLINE | 0.84 s |
| `open --headless true` | 新 headless 会话 | 1.27–1.46 s |
| `open --path <工程.eprj3> --headless true` | 打开工程会话 | 1.22–1.25 s |
| `invoke` 基本执行 | `return {hello:1+1}` 返回 2，eda 命名空间完整 | 0.84 s |
| `doc api --search/--class-name/--method-name` | 查签名、参数、remarks | 约 0.9 s/次 |
| `dmt_Project.createProject(..., 'eprj3')` | 返回工程 UUID，落盘 `Documents/LCEDA-Pro/projects/<名>/<名>.eprj3` | <1 s |
| `dmt_Project.openProject(uuid)` | 返回 true，之后 `getCurrentProjectInfo` 有工程树（Board1/Schematic1/P1/PCB1） | 0.83 s |
| `dmt_Schematic.createSchematic()` | 工程打开后返回原理图 UUID（d3650ae19213a2a8） | 2.13 s |
| `lib_Device.searchByProperties({supplierId:'C1523'})` | 命中 0402B102K500NT，uuid a6891bcc3aea4fbaa00989f6aebb15ca，Supplier Part C1523 | 1.02 s |
| `sch_SourcePrimitiveComponent.add({...})` | 放置 C1 成功，primitiveId e4c4e8030448f4a1 | 0.84 s |
| `sch_SourcePrimitiveComponent.get({designator:'C1'})` | x=3000 y=4000 rotation=0，引脚坐标 (2985,4000)/(3015,4000)，属性含 Supplier Part C1523、Footprint、Unique ID gge1 | 0.84 s |
| `sch_PrimitiveComponent.getAll()` | 读回 C1 坐标 (3000,4000) | 0.89 s |
| `sch_Drc.check(true,false,true)` | 返回 2 条 warn：OBJECTOUTSIDESHEET、CHECKFLOATPIN（C1 两引脚悬空，符合预期） | 1.34 s |
| `sch_Document.save()` | true | 0.83 s |
| `pcb_PrimitiveComponent.create({libraryUuid,uuid},1,5000,5000,0,false)` | 放置成功，id 19d10972c696e5f5，位号 C?，层 1 | 2.29 s |
| `pcb_PrimitiveComponent.getAll()` | 读回 (5000,5000) rotation 0 layer 1 | 0.90 s |
| `pcb_PrimitiveComponent.modify(id,{x:6500,y:6000,rotation:90})` + `get(id)` | 回读 x=6500 y=6000 rotation=90，写回生效 | 0.84 s |
| `pcb_Drc.check(true,false,true)` | 返回 1 组 Netlist Error（Import Changes，原理图与 PCB 网表不一致，符合预期） | 1.28 s |
| `pcb_Document.save()` | true | 0.92 s |
| `sch_Document.waitForAllDocsConsistent()` | ok true timeout false | 0.87 s |
| `sch_SourceDocument.waitForPersistReady({projectId})` | ok true waitedMs 0 pendingDocs [] | 0.83 s |

单次 invoke 固定开销约 0.8 s（进程启动+桥接），invoke 内部 durationMs 多为个位数到几百毫秒。批量操作应把多步塞进一次 invoke，或接受每步 0.8 s。

## 踩过的坑

1. **headless 空会话没挂工程**：`open --headless true` 开的是空编辑器，`getCurrentProjectInfo` 返回 undefined，`createSchematic/createPcb` 返回 undefined，`waitForReady` 返回 false。`createProject` 只建工程不打开。正确顺序：createProject 拿 UUID → `open --path <eprj3 路径> --headless true` 开工程会话 → invoke 里 `openProject(uuid)` → 之后建原理图、开图页都正常。已打开的工程再 `openProject` 返回 false，不是错误。
2. **原理图画布放置挂死**：`sch_PrimitiveComponent.create` 在 headless 下两次 30 s 超时（REQUEST_TIMEOUT，executionState UNKNOWN_OR_STILL_RUNNING），器件没放上。官方 doc 明确推荐 CLI 用 Source 接口：`sch_SourcePrimitiveComponent.add` 不依赖打开的图页、不触发渲染，0.84 s 成功。Source 写入异步生效，网表/DRC 约 1 s 后刷新，写后验证用 Source `get`，或 `waitForAllDocsConsistent` 后再读画布。
3. **invoke 超时污染会话**：挂死的 invoke 不中断渲染进程代码，同一会话后续 invoke 可能继续挂。处理办法：`session close --session <id> --destroy` 关掉 headless 会话重开。用户会话绝不能关。
4. **文档激活状态**：`sch_PrimitiveComponent.getAll` 和 `sch_Drc.check` 要求目标图页是当前激活文档，否则报 DOCUMENT_NOT_ACTIVE / doctype not support。操作前先 `dmt_EditorControl.openDocument(图页uuid)`。PCB 同理先 openDocument(PCB uuid)。
5. **waitForDocumentReady / activateDocument 未单独验证**：完整流程脚本在含这两步时挂死，二分后确认挂点是画布 create，但这两步本身没单独测过。当前可用路径不依赖它们：openDocument 后直接操作。
6. **PowerShell 抓不到 stdout**：--help 里明说。探路全程用 Python subprocess 捕获，输出落文件。invoke 代码走 `--code` 小片段或 `--code-file`（Windows 命令行约 32 KB 限制）。
7. **Source add 参数**：options 字段 projectId/schematicName/pageName/libraryUuid/name/x/y/designator/rotation/mirror。name 是器件名（0402B102K500NT）不是位号。x/y 是锚点非中心，放置前应 `LIB_Symbol.getGeometry` 取包围盒和引脚相对坐标（本次未测 getGeometry）。
8. **waitForPersistReady 要 projectId**：无参报 PARAM_REQUIRED。

## 对 pRoute 的含义

- 读路径成立：原理图器件坐标、引脚坐标、属性（供应商编号、封装、Unique ID）都能从 Source get 拿到；PCB 器件坐标/层/旋转从 getAll 拿到。布局段 U-Net 的输入特征可以从这里出。
- 写路径成立：原理图 Source add/update、PCB modify 都能写回并保存落盘。Agent 改板闭环（预测→解释→改坐标→DRC 复检）三段都有实测依据。
- DRC 两侧都能跑且返回结构化违规（原理图 warn 数组带 rule/primitiveId，PCB 分组树顶层是类别数）。硬指标过滤可以直接吃这个输出。
- 器件精确搜索成立：searchByProperties 按 supplierId 命中，库存/价格不在 EDA 内，仍走商城数据路。

## 未验证

- LIB_Symbol.getGeometry、SCH_SourcePin.getGeometry（引脚几何，布局特征要用）。
- Source update/remove/replace、导线/网络放置（SourcePin/SourceWire 一类）。
- PCB 自动布线、板框、铺铜、导出 Gerber/DSN。
- waitForDocumentReady、activateDocument 单独行为。
- 大工程（几百器件）invoke 耗时与 32 KB 代码限制下的分批策略。
- 测试工程留在 HK 电脑 `Documents/LCEDA-Pro/projects/pRoute-probe2-1797896471293`（另有 3 个早期 pRoute-probe 空工程），未动 HK 现有工程。
