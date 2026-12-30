# Grok + Clash 实机验证 2026-12-30

- 宿主：嘉立创 EDA 专业版 V4.1.140，工程 pRoute-eda-loop PCB1
- 插件包：proute-predict_v0.3.6.eext，54,665 字节，SHA256 8c9356b5e1fdc146fc77b6ccf9a6fb529fed8544dab429120701efd1071da790
- 前置：HK 开 Clash（东京节点/系统代理）后，国外域名在 EDA sys_ClientUrl 层通了。此前无 Clash 时 https://api.x.ai/v1 与 Teamo .com 均回 HTTP 500 {"success":false,"code":500,...}，非模型/key 问题。

## 结果
- API 设置：地址 https://api.x.ai/v1，模型 grok-4.6，高级参数 {"reasoning_effort":"low"}，key HK 本人填。测试连接：连接通，HTTP 200，模型名在列表里。点「完成（保存并关闭）」保存成功自动关窗。配置覆盖了原 Teamo.cn+qwen4-max，切回需重填。
- 工程先 Ctrl+S 保存。
- 菜单四项齐：布线前预测 / AI 按标注改布局 / API 设置 / 关于 pRoute。
- AI 按标注改布局：加载弹窗显示 grok-4.6、已等秒数在走。约十余秒出确认弹窗：提 5 个移位、1 个被校验拦下。移位 C1 dx-3 dy3、R4 dx-4 dy4.5、C6 dx-5 dy-0.5、Q2 dx-1.5 dy2.1、R5 dx-3.5 dy0（mm）。疏散计划主热点 35,16.5mm 朝下左空区向左、纵向少动、只移候选器件。
- 预览 p 0.611 -> 0.431，变差。按 p 涨才应用的口径已取消，弹窗提示「已取消，板子没动」。未写回、未复检，板子保持 p=0.611 弃权基线。
- 判断：Grok 链路在 EDA 内实机通了（连接+chat 回移位+校验+确认弹窗全链），但这块板 B 版提示词下 Grok 改差，和 qwen4-max（0.611->0.419）、oasis 三版全降同一 pattern，方向不对提示词结构救不了。视频别用这例的改差结果当改好演示；可用的实机证据是连接通、加载弹窗、确认弹窗和取消兜底。

## 截图
- 01-grok-settings-http200.jpg 设置页 HTTP 200
- 02-menu-four.jpg 菜单四项
- 03-ai-loading-grok.jpg 加载弹窗 grok-4.6 已等 7 秒
- 04-ai-confirm-grok-p0611-to-0431.jpg 确认弹窗 5 移位预览变差
- 05-cancelled-board-unchanged.jpg 取消后板子没动

## 未验
- Grok 写回+复检（预览变差未应用）；清空按钮（真 key 未测）；ExternalApi 实机调用；Teamo .com 在 Clash 下未再测（同理应通，可后续验 sonnet/gpt）。
