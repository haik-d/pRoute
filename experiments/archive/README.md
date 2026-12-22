# 候选模型归档

选定模型: `random_forest` (选型规则见 manifest.json). `model.pkl` 只留本地不推仓, manifest.json 记录其 sha256 与大小.

复现:

```bash
python experiments/candidate_benchmark.py <benchmarks.jsonl> --out experiments/archive
```

文件: manifest.json (清单/版本/复现命令), features.json (特征清单), metrics.json (各候选 5 折 OOF 指标 + permutation/SHAP), importance.csv, oof_predictions.csv (逐板折外预测).
