"""案例3 三块真实板 triage 判定。固定种子 20261225。"""
import json, os
np_seed=20261225
base=os.path.join(os.path.dirname(__file__),'..','data')
cases=json.load(open(base+'/demo_v2_cases.json'))['cases']
for c in cases:
    print(f"{c['tier']} {c['key']} p={c['p_board_struct_oof']:.3f} 预测集={c['conformal_set']} "
          f"真实快速={'成功' if c['true_fast'] else '失败'} 真实高努力={'成功' if c['true_high'] else '失败'}")
    print(f"  建议: {c['triage_advice']}")
