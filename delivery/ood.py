"""OOD 弃权检测: 247 板 44 特征参考分布 -> 稳健 z 分数 + 越界计数。

动机(2026-12-25 外部审查): 已布通的长条板(155x30mm)因固定网格特征
pindens_peak/smooth_peak 突破训练最大值, 被模型最笃定地判 {0}。
共形保证只在同分布(可交换)下成立, 分布外必须弃权而不是硬报。

分数: 特征按模型 log_features 做 log1p 后, 以训练中位数/IQR 稳健标准化,
score = sqrt(mean(min(z^2, 25))); exceed = 落在训练 [min,max] 外的特征数。
阈值取训练集自身 score 的 95 分位与 exceed 的 95 分位(见
data/ood_reference.json, 由本文件 __main__ 从 data/struct_feats.json 生成)。
任一超阈 -> ood=True, 调用方强制预测集 {0,1} 并明标弃权原因。
注: 阈值在训练集上标定, 训练内约 5% 会被标 OOD, 这是弃权代价, 明说。
"""
import json, math, os

HERE = os.path.dirname(os.path.abspath(__file__))
REF_PATH = os.path.join(HERE, "data", "ood_reference.json")


def _t(v, log):
    return math.log1p(max(v, 0.0)) if log else float(v)


def build_reference():
    feats = json.load(open(os.path.join(HERE, "data", "struct_feats.json")))
    model = json.load(open(os.path.join(HERE, "data", "gbm_struct_model.json")))
    names = model["features"]; logs = set(model["log_features"])
    boards = list(feats.values())
    stats = {}
    for n in names:
        vals = sorted(_t(b[n], n in logs) for b in boards)
        def q(p):
            pos = (len(vals) - 1) * p; lo = int(math.floor(pos)); hi = int(math.ceil(pos))
            return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)
        iqr = q(0.75) - q(0.25)
        stats[n] = dict(median=q(0.5), scale=(iqr / 1.349 if iqr > 0 else
                        max((vals[-1] - vals[0]) / 4, 1e-9)),
                        lo=vals[0], hi=vals[-1], log=n in logs)
    ref = dict(n_train=len(boards), features=names, stats=stats)
    scores = [assess(b, ref) for b in boards]
    ss = sorted(s["score"] for s in scores); ee = sorted(s["exceed"] for s in scores)
    def pct(a, p):
        pos = (len(a) - 1) * p; lo = int(math.floor(pos)); hi = int(math.ceil(pos))
        return a[lo] + (a[hi] - a[lo]) * (pos - lo)
    ref["score_p50"] = pct(ss, 0.5); ref["score_p95"] = pct(ss, 0.95)
    ref["exceed_p95"] = pct(ee, 0.95)
    ref["threshold_score"] = ref["score_p95"]
    # 训练板自身 exceed 恒为 0(min/max 同源), 不能用其分位定阈;
    # 新板每特征越界概率约 2/248, 44 特征期望约 0.35 个, >=2 个即异常
    ref["threshold_exceed"] = 1
    ref["train_flag_rate"] = sum(
        1 for s in scores
        if s["score"] > ref["threshold_score"] or s["exceed"] > ref["threshold_exceed"]
    ) / len(scores)
    json.dump(ref, open(REF_PATH, "w"), ensure_ascii=False, indent=1)
    return ref


_REF = None


def load_reference():
    global _REF
    if _REF is None:
        _REF = json.load(open(REF_PATH))
    return _REF


def assess(feats, ref=None, geometry=None):
    """geometry 可选 dict: aspect(长宽比), cell_um(128 网格格边长)。
    长条板(aspect>=4)或格边长>1000um 时固定网格把细间距焊盘压进同格,
    特征物理尺度漂移(STM32Ruler 155x30mm 实测), 直接标 OOD。"""
    ref = ref or load_reference()
    zs, exceed, worst = [], 0, []
    for n in ref["features"]:
        st = ref["stats"][n]
        v = _t(feats.get(n, 0.0), st["log"])
        z = (v - st["median"]) / st["scale"]
        zs.append(min(z * z, 25.0))
        if v < st["lo"] or v > st["hi"]:
            exceed += 1
            worst.append((abs(z), n))
    score = math.sqrt(sum(zs) / len(zs))
    worst.sort(reverse=True)
    ood = bool(ref.get("threshold_score") is not None and
               (score > ref["threshold_score"] or exceed > ref["threshold_exceed"]))
    geo_reason = None
    if geometry:
        if geometry.get("aspect", 0) >= 4:
            ood, geo_reason = True, f"长宽比 {geometry['aspect']:.1f}>=4 长条板"
        elif geometry.get("cell_um", 0) > 1000:
            ood, geo_reason = True, f"网格格边长 {geometry['cell_um']:.0f}um>1000um"
    return dict(ood=ood, score=round(score, 3), exceed=exceed,
                threshold_score=round(ref["threshold_score"], 3) if ref.get("threshold_score") else None,
                threshold_exceed=ref.get("threshold_exceed"),
                worst_features=[n for _, n in worst[:5]], geometry_reason=geo_reason)


if __name__ == "__main__":
    r = build_reference()
    print({k: r[k] for k in ("n_train", "score_p50", "score_p95", "exceed_p95",
                             "threshold_score", "threshold_exceed", "train_flag_rate")})
