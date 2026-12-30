"""证据型报告导出: 同一份结果出 Markdown / HTML / JSON, 每条结论带可核验数值。"""
import html, json, os

def _rows(result):
    keys = ["input","components","pins","p_fast_success","conformal_set",
            "triage_advice","verdict","model","q","conformal_coverage_test"]
    return [(k, result[k]) for k in keys if k in result and result[k] is not None]

def to_markdown(result, title="pRoute 布线前预测报告"):
    lines = [f"# {title}", "", "| 项 | 值 |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in _rows(result)]
    lines += ["", "口径: p = FreeRouting 快速档布通概率 (千板版 train462, "
              "test231 AUC 0.851, 覆盖 0.883/名义 0.90), 非嘉立创布通保证。"
              "弃权 {0,1} 表示拿不准, 先跑快速档。"]
    return "\n".join(lines) + "\n"

def to_html(result, title="pRoute 布线前预测报告"):
    rows = "".join(f"<tr><td>{html.escape(str(k))}</td><td>{html.escape(str(v))}</td></tr>"
                   for k, v in _rows(result))
    return (f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>"
            f"<h1>{html.escape(title)}</h1><table border=1>{rows}</table>"
            "<p>口径: p = FreeRouting 快速档布通概率 (test231 AUC 0.851, "
            "覆盖 0.883/名义 0.90), 非嘉立创布通保证。</p>\n")

def export(result, outdir, basename="proute-report"):
    os.makedirs(outdir, exist_ok=True)
    paths = {}
    for ext, text in [("md", to_markdown(result)), ("html", to_html(result)),
                      ("json", json.dumps(result, ensure_ascii=False, indent=1))]:
        p = os.path.join(outdir, f"{basename}.{ext}")
        open(p, "w", encoding="utf-8").write(text)
        paths[ext] = p
    return paths
