"""HTML 报告生成器：汇总、失败分类、历史趋势。"""
import json
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).parent
TEMPLATE_DIR = ROOT / "templates"
TEMPLATE_NAME = "report.html"
REPORT_FILE = ROOT / "reports" / "report.html"
HISTORY_LIMIT = 10

CATEGORY_COLORS = {
    "状态码不符": "#c0392b",
    "关键字缺失": "#dd6b20",
    "反向关键字命中": "#b83280",
    "字段不符": "#6b46c1",
    "耗时超标": "#b7791f",
    "超时": "#4a5568",
    "请求异常": "#2d3748",
    "响应非JSON": "#2c7a7b",
    "配置错误": "#a0aec0",
}


def _history_path(output):
    history_dir = output.parent / "history"
    history_dir.mkdir(parents=True, exist_ok=True)
    return history_dir / "runs.jsonl"


def _append_history(summary, path):
    record = {key: summary[key] for key in ("time", "total", "passed", "failed", "pass_rate", "duration")}
    with path.open("a", encoding="utf-8") as fp:
        fp.write(json.dumps(record, ensure_ascii=False) + "\n")


def _read_history(path):
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def _donut(categories, failed):
    if not failed:
        return "", []
    slices, legend, start = [], [], 0.0
    for item in categories:
        pct = item["count"] * 100 / failed
        end = min(start + pct, 100)
        color = CATEGORY_COLORS.get(item["name"], "#718096")
        slices.append(f"{color} {start:.2f}% {end:.2f}%")
        legend.append({**item, "pct": round(pct, 1), "color": color})
        start = end
    return "conic-gradient(" + ", ".join(slices) + ")", legend


def _trend(history, width=640, height=90):
    if len(history) < 2:
        return "", width, height
    pad, count = 8, len(history)
    points = []
    for index, record in enumerate(history):
        x = pad + index * (width - 2 * pad) / (count - 1)
        y = pad + (height - 2 * pad) * (1 - record["pass_rate"] / 100)
        points.append(f"{x:.1f},{y:.1f}")
    return " ".join(points), width, height


def generate_report(summary, results, output=REPORT_FILE):
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    history_path = _history_path(output)
    _append_history(summary, history_path)
    history = _read_history(history_path)[-HISTORY_LIMIT:]

    donut, legend = _donut(summary["categories"], summary["failed"])
    trend_points, trend_w, trend_h = _trend(history)

    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    html = env.get_template(TEMPLATE_NAME).render(
        summary=summary,
        results=results,
        donut=donut,
        legend=legend,
        history=history,
        trend_points=trend_points,
        trend_w=trend_w,
        trend_h=trend_h,
    )
    output.write_text(html, encoding="utf-8")

    stamp = summary["time"].replace("-", "").replace(":", "").replace(" ", "-")
    snapshot = history_path.parent / f"report-{stamp}.html"
    snapshot.write_text(html, encoding="utf-8")
    return output, snapshot
