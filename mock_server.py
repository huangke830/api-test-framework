"""本地 Mock 服务，供 CI 和无外网环境演示使用。

响应字段与真实 agent 接口保持一致，覆盖 cases.xlsx 中 agent 的用例：
    /api/health、/api/resume/knowledge、/api/resume/extract
用法：python mock_server.py [port]
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            self._send(200, {"status": "ok"})
        elif self.path == "/api/resume/knowledge":
            self._send(200, {"count": 2, "titles": ["简历评分标准", "技能清单"]})
        else:
            self._send(404, {"detail": "Not Found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            data = {}

        if self.path == "/api/resume/extract":
            resume = data.get("resume", "")
            skills = ["Python", "pytest"] if "pytest" in resume else []
            self._send(200, {"skills": skills, "skill_count": len(skills), "length": len(resume)})
        else:
            self._send(404, {"detail": "Not Found"})

    def log_message(self, fmt, *args):
        pass


def main(port=8000):
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)
