"""HTML 报告生成器。"""
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

ROOT = Path(__file__).parent
TEMPLATE_DIR = ROOT / "templates"
TEMPLATE_NAME = "report.html"
REPORT_FILE = ROOT / "reports" / "report.html"


def generate_report(summary, results, output=REPORT_FILE):
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)), autoescape=True)
    html = env.get_template(TEMPLATE_NAME).render(summary=summary, results=results)
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")
    return output
