# 多模型交叉验预注册（2026-12-25，跑前写死）

- 目的：质检标注独立交叉验。模型不进判定链，只评独立判断与 pRoute 一致性。
- 板单：247 板 OOF 池，seed=20261225，y（FreeRouting 快速档成功）分层各抽 10，
  同谱系组最多 1 块，匿名 B01-B20。真值与 pRoute p 不给模型。
- 输入（纯文本）：每板 8 个结构特征原值 + 定义：
  pindens_smooth_peak, pindens_peak, rudy_p99, rudy_peak,
  rudy_over_1.0cap_frac, cut19_ratio_mean, pin_nn_frac_lt0.5, pin_in_overflow_frac。
  值越大拥塞/穿越压力越高（pin_nn_frac_lt0.5 为近邻焊盘占比）。
- 模型 6 家（TeamoRouter，各 1 次调用判 20 板）：
  claude-sonnet-5-6, gpt-5.4-mini, gemini-4-hydrogen-free,
  deepseek-flash-free, glm-5.3-flash-free, doubao-seed-2.1-pro。
  max_tokens=6000。解析失败/空输出记失败，不删、不重试换模型。
- 输出：JSON 数组，board/verdict(pass|revise|abstain)/
  prob_fast_success(0-1)/top_feature。
- 指标：prob 的 AUC（对 y）、0.5 阈值准确率、弃权率、
  非弃权选择性准确率、与 pRoute 共形 verdict 一致率
  （p>0.716 pass，p<0.284 revise，其余 abstain；q=0.716）。
  top_feature 与该板 8 特征中稳健 z 最大者的一致率只作代理，
  不是空间热点命中（无空间真值，不冒充）。
- 平凡基线同表：永远 abstain（覆盖 0）、永远 pass、永远 revise、
  pRoute 本身（同 20 板）。基率 y=1 占 10/20（分层抽样，非自然基率 118/247）。
- 成本：报每家 usage tokens；relay 不暴露单价，免费模型标注 free，
  付费只报 tokens 不编人民币金额。
- 局限预先声明：n=20 只验协议与一致性，不作模型排名结论；
  特征摘要非完整布局，模型判断上限受输入所限。
