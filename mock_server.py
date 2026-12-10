"""本地 Mock 服务，供 CI 和无外网环境演示使用。

响应契约与真实 agent-app 保持一致，覆盖 cases.xlsx 中 agent 的全部用例：
    GET  /api/health、/api/resume/knowledge、/api/resume/plugins、/openapi.json
    POST /api/resume/extract、/api/resume/validate
用法：python mock_server.py [port]
"""
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

SKILL_KEYWORDS = [
    "Python", "Java", "pytest", "requests", "SQL", "Linux", "Git",
    "Selenium", "Playwright", "JMeter", "Postman", "Fiddler", "Charles",
    "Allure", "Jenkins", "MySQL", "Redis", "接口测试", "自动化测试",
    "性能测试", "用例设计", "缺陷管理", "禅道", "Jira",
]

DIMENSIONS = ["个人信息完整性", "教育背景相关性", "工作经历价值性", "技能证书匹配度"]


def extract_info(resume):
    phone = re.search(r"1[3-9]\d{9}", resume)
    email = re.search(r"[\w.\-]+@[\w.\-]+\.\w+", resume)
    skills = [s for s in SKILL_KEYWORDS if s.lower() in resume.lower()]
    name_match = re.search(r"姓名[：:]\s*(\S+)", resume)
    if not name_match:
        for line in resume.splitlines():
            first = line.strip()
            if first and re.match(r"^[\u4e00-\u9fa5]{2,4}$", first):
                name_match = re.match(r"^([\u4e00-\u9fa5]{2,4})$", first)
                break
    return {
        "has_name": bool(name_match),
        "phone": phone.group(0) if phone else None,
        "email": email.group(0) if email else None,
        "has_intent": bool(re.search(r"求职意向[：:]\s*\S+", resume)),
        "skills": skills,
        "skill_count": len(skills),
        "length": len(resume),
    }


def validate_scores(scores, overall):
    issues = []
    values = []
    for dim in DIMENSIONS:
        value = scores.get(dim)
        if value is None:
            issues.append(f"{dim}未评分")
        elif value < 0 or value > 10:
            issues.append(f"{dim}分数{value}超出0到10范围")
        else:
            values.append(value)

    computed = round(sum(values) / len(values), 1) if len(values) == len(DIMENSIONS) else None
    if overall is None:
        issues.append("总体评分缺失")
    elif computed is not None and abs(overall - computed) > 0.15:
        issues.append(f"总体评分{overall}与四维平均{computed}不一致")

    return {
        "valid": len(issues) == 0,
        "issues": issues,
        "computed_overall": computed,
        "given_overall": overall,
    }


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw.decode("utf-8", "replace")

    def do_GET(self):
        routes = {
            "/api/health": lambda: (200, {"status": "ok"}),
            "/api/resume/knowledge": lambda: (200, {
                "count": 6,
                "titles": ["简历评分标准", "个人信息完整性评分标准", "教育背景相关性评分标准",
                           "工作经历价值性评分标准", "技能证书匹配度评分标准", "软件测试岗位核心技能清单"],
            }),
            "/api/resume/plugins": lambda: (200, {"plugins": ["extract_info", "validate_scores"]}),
            "/openapi.json": lambda: (200, {
                "openapi": "3.1.0",
                "info": {"title": "打招呼助手", "version": "2.0.0"},
                "paths": {},
            }),
        }
        if self.path == "/api/resume/extract":
            self._send(405, {"detail": "Method Not Allowed"})
        elif self.path in routes:
            self._send(*routes[self.path]())
        else:
            self._send(404, {"detail": "Not Found"})

    def do_POST(self):
        data = self._read_json()

        if self.path == "/api/resume/extract":
            if not isinstance(data, dict):
                self._send(422, {"detail": [{
                    "type": "model_attributes_type",
                    "loc": ["body"],
                    "msg": "Input should be a valid dictionary or object to extract fields from",
                    "input": data,
                }]})
            elif "resume" not in data:
                self._send(422, {"detail": [{
                    "type": "missing", "loc": ["body", "resume"],
                    "msg": "Field required", "input": data,
                }]})
            elif not isinstance(data["resume"], str):
                self._send(422, {"detail": [{
                    "type": "string_type", "loc": ["body", "resume"],
                    "msg": "Input should be a valid string", "input": data["resume"],
                }]})
            elif len(data["resume"]) < 1:
                self._send(422, {"detail": [{
                    "type": "string_too_short", "loc": ["body", "resume"],
                    "msg": "String should have at least 1 character", "input": "",
                }]})
            else:
                self._send(200, extract_info(data["resume"]))
        elif self.path == "/api/resume/validate":
            scores = data.get("scores") if isinstance(data, dict) else {}
            overall = data.get("overall") if isinstance(data, dict) else None
            self._send(200, validate_scores(scores or {}, overall))
        elif self.path in ("/api/health", "/api/resume/knowledge", "/api/resume/plugins"):
            self._send(405, {"detail": "Method Not Allowed"})
        else:
            self._send(404, {"detail": "Not Found"})

    def log_message(self, fmt, *args):
        pass


def main(port=8000):
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
