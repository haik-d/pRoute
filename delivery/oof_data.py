"""OOF 预测加载: 优先 data/oof_struct.json(文本版, 随仓库分发),
回退 data/oof_struct.npz(本地原文件, 不随仓库分发)。两者数值逐位相等。
返回 dict: keys 为 list[str], 其余为 numpy 数组。"""
import json, os
import numpy as np

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")


def load_oof():
    jp = os.path.join(DATA, "oof_struct.json")
    if os.path.exists(jp):
        raw = json.load(open(jp))
        return {k: (v if k == "keys" else np.array(v))
                for k, v in raw.items() if not k.startswith("_")}
    d = np.load(os.path.join(DATA, "oof_struct.npz"))
    return {k: (list(d[k]) if k == "keys" else d[k]) for k in d.files}
