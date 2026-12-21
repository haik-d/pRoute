# 嘉立创 EDA CLI（lceda-pro）与 .eprj3 深挖（2026-12-22）

来源：官方 CLI 页 https://prodocs.lceda.cn/cn/api/guide/cli.html ；cli-for-ai https://prodocs.lceda.cn/public/docs/cli-for-ai.html ；GitHub https://github.com/easyeda/easyeda-client-cli 。文档可能滞后于已装客户端，以本机 --help 和 doc 命令为准。

## 版本与形态
- 桌面客户端 V4.1.70+ 内置 CLI，网页版不支持会话/桥接。国内版可执行文件 lceda-pro，国际版 easyeda-pro。
- 同一二进制既启 GUI 又做 CLI；本地桥接服务与编辑器通信，同一时间只有一个桥接活跃。
- --help / doctor / doc api / doc format / format validate 无需编辑器运行；其余作用于窗口的命令走桥接。
- 统一 JSON 信封 {ok,value,logs,durationMs}；失败 {ok:false,error:{code,message}}。invoke 的 ok:true 只表示 JS 跑完，业务结果看 value；format validate 的 ok:true 可与 value.ok:false 并存。
- PowerShell 抓不到 stdout，用 bash/Git Bash 或 | Out-String。

## CLI 命令全表
- activate（--new-window）：唤起服务器窗口
- open [--path .eprj/.eprj2/.eprj3/.elib] [--headless bool]：开工程返回 sessionId；.eprj3 双向同步；不带 path 开空编辑器
- stop：优雅停服务器
- doctor：探测端点（endpoint/connected/bridgeVersion/versionMatch/resultChannel）
- session list / close [--destroy] / abort（强杀丢未保存）
- mode query / mode switch --target offline|half_offline（全局立即生效并持久化；online 不能切入也不能切出）
- invoke --session [--code|--code-file 文件或 -] [--fn run] [--args JSON对象] [--ext-uuid eda] [--timeout ms 默认60000 最大86400000]
- functions --session：列会话已知扩展
- doc api [--class-name] [--method-name] [--search 关键词]；doc external --session；doc format [--class-name] [--search]
- format validate --file [--lenient] [--no-schema] [--max-problems] [--fail-on-problem]
- 全局 --help / --search <query> / --mcp stdio|http [--host 127.0.0.1] [--port 3030] [--token] [--cors]

## invoke 与扩展 API
- 代码是 async 函数体，return 序列化回传，可直接 await；参数经 __CLI__.args（须 JSON 对象，数组在 MCP 下被拒）。
- --ext-uuid 默认 eda，完整权限：读写本地文件、系统接口。CLI 默认开全部权限。
- --code 受 Windows 约 32KB 命令行限制，超限 spawn 即 ENAMETOOLONG 且无 JSON 信封；大代码用 --code-file。
- 超时只是 CLI 停止等待，代码不中断、迟到结果丢弃。批量建议每批 20-25 个器件。
- 每次 invoke 是全新函数体，变量不跨调用持久，上下文要重推导或 --args 传入。
- 类前缀：DMT_ 工程/板/原理图/PCB/编辑器控制；SCH_ 原理图；PCB_ PCB；LIB_ 器件库；SYS_ 系统；E*_ 枚举。数百个类，doc api 渐进披露：列类→列方法→完整签名+可运行示例（多数方法有示例，非全部）。
- 原理图 Source 类（首选，公开签名）：SCH_SourcePrimitiveComponent add/addNetFlag/update/updateAttribute/replace/remove/removeNetFlag/get；SCH_SourcePrimitiveWire add/remove/removePinWires；SCH_SourcePrimitiveAttribute addNetLabel/updateNetLabel/removeNetLabel；SCH_SourcePin getGeometry/setNoConnect；SCH_SourceDocument getPersistState/waitForPersistReady/getFunctionGroups/transformFunctionGroup/removeFunctionGroup；图形图元 Arc/Circle/Polygon/Rectangle/Text。
- 文档层原理图：SCH_PrimitiveComponent create/createNetFlag/modify/getAllPinsByPrimitiveId/getAll；SCH_PrimitiveWire create/getAll；SCH_Drc.check(strict,userInterface,includeVerboseError)；SCH_ManufactureData getNetlistFile/getBomFile(csv/xlsx)/getPngFile/getComponentsOrderUrl/getSmtComponentsOrderUrl；SCH_Document save/waitForAllDocsConsistent。
- PCB：PCB_PrimitiveComponent/Line/Polyline create/modify；PCB_MathPolygon.createPolygon；PCB_Document save/importChanges(force跳确认)/startAutoRouting/getAutoJobStatus/getAutoJobLog/cancelAutoJob/zoomToBoardOutline/beginCommandGroup/commit/rollback；PCB_Drc.check/checkDetailed（兼做原理图-PCB 网表比对）；PCB_Net.getAllNetsName；PCB_ManufactureData getGerberFile/getBomFile/getPickAndPlaceFile/get3DFile(STEP)/getPdfFile/getNetlistFile/getInteractiveBomFile 及下单 URL 类 getPcbOrderUrl/getComponentsOrderUrl/getSmtComponentsOrderUrl/getLayoutOrderUrl/get3DShellOrderUrl。另有网络类/差分对/等长组/铺铜/IPC-2581/ODB++。
- PCB/DMT Source 类（PCB_SourcePrimitiveComponent、DMT_Source*、SCH_SourceDrc）为 @alpha，doc api 无可调用签名；PCB_SourceDocument 不在 eda 帮助命名空间。PCB 侧目前靠文档层 API。
- 工程：DMT_Project createProject/openProject/getCurrentProjectInfo/getAllProjectsUuid/waitForReady；DMT_Schematic createSchematic/createSchematicPage；DMT_Pcb createPcb；DMT_Board createBoard/getAllBoardsInfo；DMT_EditorControl openDocument/waitForDocumentReady/zoomToAllPrimitives/getCurrentRenderedAreaImage。
- 系统：SYS_FileSystem saveFileToFileSystem（无 force，已存在返回 false 须先删）/readFileFromFileSystem/listFilesOfFileSystem/deleteFileInFileSystem/getProjectsPaths/getEdaPath/getLibrariesPaths；SYS_Environment isClient/isHalfOfflineMode/getEditorCurrentVersion/getUserInfo；SYS_Timer.setTimeoutTimer；SYS_Window.open。
- 下单 API 静默生成真实订单数据并返回 URL，不开页面、不查 DRC、自动过确认；不满足条件返回 undefined。place*Order 是交互 beta 不要用。下单区 beta 可能变。

## 器件搜索与放置
- LIB_LibrariesList.getSystemLibraryUuid()；LIB_Device.search(关键词) 模糊搜索，可能返回近似件或社区伪编号，不能假设精确。
- 精确查：getByLcscIds() 按立创编号、searchByProperties()、batchSearchDevices() 批量选型（cli-for-ai 英文版写明，中文页未提）。
- search 返回 name/uuid/libraryUuid，立创编号在 otherProperty.supplierId（英文版）/ supplierId（中文版示例），以本机 doc api 为准。
- 半离线下系统库查询走在线，含真实器件、立创编号、封装、3D 模型，search 结果可直接喂放置 API。
- Source 放置：sch_SourcePrimitiveComponent.add({projectId,schematicName,pageName,libraryUuid,name,x,y,designator,rotation,mirror})，坐标是器件锚点非中心；先 LIB_Symbol.getGeometry 看符号范围，放置后 SCH_SourcePin.getGeometry 读引脚连接点/side/length/direction/bodyBBox，禁止自己算引脚坐标。
- properties 里不能塞内部键（Symbol/Device/Footprint/Unique ID），会被拒；回写 get 结果前先剥掉。
- 文档层放置：先 openDocument+waitForDocumentReady，sch_PrimitiveComponent.create(lib,x,y,?,rotation,...) 后读 otherProperty 快照，modify 一次写回 designator+otherProperty；getAllPinsByPrimitiveId 读引脚。
- 导线：Source 版原样写入不合并不吸附，端点必须与引脚点精确一致，段须水平/垂直，T 型连接要先把已有线拆两段，线穿过引脚不算连接。文档层版相邻段自动合并。
- 网络标识：addNetFlag / createNetFlag，类型 Power/Ground/AnalogGround/ProtectGround。
- 自动布线：startAutoRouting({optimization:2}) 极速引擎，engineConfig 控层方向/网络类线宽/差分；极速下 RoutingNets/cornerStyle/layers/ignoreNets 不生效，非法层字段在返回 jobId 前抛 INVALID_PARAM。作业模型轮询 getAutoJobStatus，只有 completed 提交几何，超时/失败/cancel 丢弃。元件坐标自己算（网格/功能分组）。

## headless 与半离线
- headless 是隐藏窗口渲染（hidden render），仍是完整编辑器进程，不是无头服务器；open --headless true 不弹 GUI。
- 打开工程不打开图页；文档层操作/自动布线前须 openDocument+waitForDocumentReady。Source 类按名寻址无需开页。
- 推荐组合：半离线模式+本地 .eprj3 工程+CLI/API 操作，不要让 AI 直接读写 .eprj3（双向同步并发写盘会损坏工程）。
- 半离线/全离线数据目录 %USERPROFILE%\Documents\LCEDA-Pro，config.json 的 APP_PROJECT_DIR 是工程目录列表；SYS_FileSystem 读写限于这些根及子目录（CLI 开的窗口会话可绕白名单）。导出写 projects\<工程名>\ 最省事。
- createProject 的 fileFormat（默认 EPRJ3）仅半离线/全离线生效；离线模式系统库可用但在线服务不可用，依赖云服务的脚本先 mode query。
- 模式切换全局立即、所有窗口同时变、写 config.json 重启保持、正在执行的 invoke 不受影响。

## .eprj3 结构与记录格式
- 文件夹工程：MyBoard.eprj3（索引元数据，建工程时唯一生成）+ sch/<原理图名>/<图页名>.esch2、<原理图名>.ecfg（设计规则配置）、<原理图名>.evar（装配变量）+ pcb/<PCB名>.epcb2 + panel/<面板名>.epan2。文件名即文档名。其余目录树在显式建原理图/图页/PCB/拼板后出现。
- .esch2/.epcb2/.epan2 统一记录格式：每行 {"type":...,"ticket":逻辑时钟,"id":...}||{载荷}| ，|| 分隔外壳载荷，行尾 |+LF（非 CRLF）。
- id 通常随机 16 位小写 hex，但有 keyed/singleton/composite/panel 等形态，不要只按长度字符集校验。ticket 文档内唯一，组件 ticket 小于其属性 ticket。
- 原理图记录类型 DOCHEAD/META/COMPONENT/ATTR/WIRE/LINE/TEXT；PCB 另有 PAD_NET/NET/POLY/LAYER/RULE 等。
- .esch2 是多文档串：SYMBOL（图框+器件符号）→FOOTPRINT→DEVICE（仅 DOCHEAD+META）→BLOB→SCH_PAGE（实际内容），顺序照编辑器输出。器件库内嵌文件，无独立工程库。
- .epcb2：SYMBOL×N→FOOTPRINT×N→DEVICE×N→PCB 文档（板级样板 LAYER(60)/LAYER_PHYS/RULE/PREFERENCE/PRIMITIVE/PANELIZE/D3_ATTRIBUTE + 业务 NET/COMPONENT/ATTR/PAD_NET/POLY/LINE）。
- 业务记录要点：COMPONENT partId 指向 SYMBOL 文档 PART 行 id（如 0603WAF1001T5E.1）；ATTR 一行一键值，Symbol/Device 属性指向对应文档 uuid，含 Designator/Value/Manufacturer Part/Supplier Part(立创编号)；WIRE 组+LINE 段（lineGroup 指回 WIRE，段正交）；PCB 的 PAD_NET id 为 ["PAD_NET",元件id,焊盘号,焊盘局部id] 末字段须与 FOOTPRINT 文档 PAD 行 id 一致；ATTR id=元件id+局部id（e15/e16）；pinSwapInfo 键=元件id+焊盘局部id；板框 POLY layerId=11。
- 库文档（符号/封装/器件）手写不现实，必须 API 放置保存后从磁盘采集原样复用；板级样板沿用编辑器生成不要手写；只手写业务记录。
- format validate 查结构/JSON/文档头/必填字段/跨记录引用/分组，逐条给记录、行号、字段、修复提示；--lenient 缺必填降警告（旧文件），--no-schema 跳逐记录 schema。
- 落盘后等编辑器重载复核：对象数量+DRC+截图三者齐才算完成；数量不符重写一次触发完整重载（中文页建议等 10-15 秒）。
- 坐标单位：原理图 10mil，原点左下 Y 向上，A4 1170×825；PCB mil，layerId 1 顶层 11 板框。API 角度逆时针为正；原理图文件 rotation=(360-API角度)%360，PCB angle 与 API 同向。

## 异步与已知坑
- Source 写入异步：ok 只表示进持久化队列。网表/DRC/区域查询约 1 秒后刷新，刚写完的陈旧快照不是写失败，等一秒重试。
- 四个等待屏障不可混：waitForPersistReady（落盘，默认超时 30s 上限 120s，PERSIST_TIMEOUT 可重试、PERSIST_FAILED 真失败、云工程返回 notApplicable 视为成功；getPersistState 非阻塞看 pendingDocs/pendingManifest）；waitForAllDocsConsistent（画布重建，v4.1.118+，仅原理图编辑器激活时可用，PCB 激活时返回 ok:false/timeout:false/耗时0 表示不可用非超时）；DMT_Project.waitForReady（工程树）；waitForDocumentReady（图页打开）。先批量写再统一等一次。
- 会话泄漏：批量/循环 open 必须 close --destroy，否则每个泄漏一个完整编辑器渲染进程。用户自己开的会话不要关/abort，可能丢未保存编辑。
- saveFileToFileSystem 不覆盖；重复导出同名返回 false，先删或换新目录，逐个查布尔值。
- 路径用正斜杠，写入前确认在 APP_PROJECT_DIR 内；含空格路径加引号。
- doctor connected:false=无编辑器在跑；versionMatch:false 重启编辑器，持续则升级客户端。
- 文档与示例可能滞后，本机 --help/doc 输出为唯一权威；PCB Source 类签名不要抄文档。
- GUI 专属步骤（如导入 .eext 扩展）只能用户做，在线版不支持。
- MCP http 暴露到 localhost 外必须显式 --host 并设 --token，否则任何能连上的客户端都能操作编辑器。

## Agent 工具层封装清单（按优先级）
P0 地基：
1. env_probe：doctor+mode query+版本/半离线检查，版本<4.1.70 或在线模式直接报错指引
2. session 管理：open(headless 可选)/list/close --destroy，区分 cli/user origin，绝不关用户会话
3. invoke 执行器：--code-file+--args+超时分级，检查 ok 与 value 业务结果，证据 JSON 落盘
4. doc 查询缓存：doc api --search/类/方法、doc format，运行时发现不猜签名
P1 设计主链：
5. project_create/open/info：createProject(EPRJ3)+建原理图/图页/PCB/Board+waitForReady
6. device_search：search 模糊+getByLcscIds 精确+batchSearchDevices 批量，结果带立创编号/封装
7. sch_place/wire/netflag：Source API 批量放置（20-25/批）、getGeometry 读引脚、导线端点精确对齐、T 型拆线
8. wait_barriers：四屏障封装，按下一步依赖选
9. drc_sch/drc_pcb：check 明细+checkDetailed，结构化违规列表
10. export：网表/BOM csv/截图 PNG/Gerber/PnP/STEP/交互 BOM，删旧文件后落盘并校验布尔值
P2 PCB 与制造：
11. pcb_outline/import_changes/place：板框折线、导入变更、坐标计算放置、命令组回滚
12. autoroute：极速引擎+作业轮询+失败丢弃处理
13. order_url：getPcbOrderUrl 等，只返回 URL 给用户确认，不自动打开（真实订单数据）
P3 格式直写（进化种群批量生成时用）：
14. eprj3 读写器：记录解析/生成、库文档采集复用、format validate 门禁、落盘后数量+DRC+截图复核
15. mcp 模式接入：--mcp stdio 供外部 Agent 调用（注意与自研工具层二选一，避免纯桥接定位）
