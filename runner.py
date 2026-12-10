"""接口测试框架执行引擎。

读 Excel 用例配置，逐条发请求、做断言、汇总结果。
新增用例只改 Excel；新增系统只改 config.py。

用法：
    python runner.py                 # 跑全部用例
    python runner.py --system agent  # 只跑某个系统
    python runner.py --quiet         # 只输出汇总
失败时进程退出码为 1，可直接用于 CI。
"""
import argparse
import json
import logging
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import requests
from openpyxl import load_workbook

from config import SYSTEMS

ROOT = Path(__file__).parent
CASES_FILE = ROOT / "cases.xlsx"
REPORT_FILE = ROOT / "reports" / "report.html"

REQUIRED_COLUMNS = ("id", "system", "method", "path", "expect_code")

log = logging.getLogger("runner")


def load_cases(path=CASES_FILE):
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    headers = [str(c.value).strip() if c.value is not None else "" for c in ws[1]]
    missing = [name for name in REQUIRED_COLUMNS if name not in headers]
    if missing:
        raise ValueError(f"Excel 缺少必填列: {', '.join(missing)}")

    cases = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        case = dict(zip(headers, row))
        if not case.get("id"):
            continue
        cases.append(case)
    return cases


def parse_json_field(value, field_name):
    if value is None or str(value).strip() == "":
        return None
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise ValueError(f"{field_name} 不是合法 JSON: {value!r}") from exc


def resolve_system(case):
    key = str(case["system"]).strip()
    system = SYSTEMS.get(key)
    if not system:
        raise ValueError(f"未知系统: {key}")
    base_url = os.environ.get(f"API_BASE_URL_{key.upper()}") or system["base_url"]
    return key, system, base_url


def build_request(case):
    key, system, base_url = resolve_system(case)
    url = base_url.rstrip("/") + "/" + str(case["path"]).lstrip("/")

    headers = dict(system.get("headers") or {})
    headers.update(parse_json_field(case.get("headers"), "headers") or {})
    cookies = dict(system.get("cookies") or {})

    raw_body = case.get("body")
    body = None
    if raw_body is not None and str(raw_body).strip() != "":
        try:
            body = json.loads(raw_body) if isinstance(raw_body, str) else raw_body
        except json.JSONDecodeError:
            body = str(raw_body)
            headers.setdefault("Content-Type", "application/x-www-form-urlencoded")

    params = parse_json_field(case.get("params"), "params") or {}
    timeout = system.get("timeout", 30)
    return key, url, headers, cookies, body, params, timeout


def get_field(payload, dotted):
    current = payload
    for part in dotted.split("."):
        current = current[int(part)] if isinstance(current, list) else current[part]
    return current


def check_response(case, resp, elapsed):
    try:
        expected_code = int(float(case.get("expect_code")))
    except (TypeError, ValueError):
        return False, f"expect_code 非法: {case.get('expect_code')!r}"

    if resp.status_code != expected_code:
        return False, f"状态码期望 {expected_code} 实际 {resp.status_code}"

    keyword = str(case.get("expect_keyword") or "").strip()
    if keyword and keyword not in resp.text:
        return False, f"响应未包含关键字 [{keyword}]"

    absent_raw = str(case.get("expect_absent") or "").replace("，", ",").strip()
    for banned in (s.strip() for s in absent_raw.split(",")):
        if banned and banned in resp.text:
            return False, f"响应不应包含 [{banned}]"

    max_ms = case.get("max_ms")
    if max_ms is not None and str(max_ms).strip() != "":
        try:
            limit = float(max_ms)
        except (TypeError, ValueError):
            return False, f"max_ms 非法: {max_ms!r}"
        if elapsed > limit:
            return False, f"耗时 {elapsed}ms 超过上限 {limit:g}ms"

    expect_fields = parse_json_field(case.get("expect_fields"), "expect_fields")
    if expect_fields:
        try:
            payload = resp.json()
        except ValueError:
            return False, "响应不是合法 JSON，无法校验 expect_fields"
        for dotted, wanted in expect_fields.items():
            try:
                actual = get_field(payload, dotted)
            except (KeyError, IndexError, TypeError):
                return False, f"响应缺少字段 {dotted}"
            if actual != wanted:
                return False, f"字段 {dotted} 期望 {wanted!r} 实际 {actual!r}"

    return True, "通过"


def run_case(case):
    result = {
        "id": case.get("id"),
        "title": case.get("title") or "",
        "system": str(case.get("system") or "").strip(),
        "method": str(case.get("method") or "GET").upper(),
        "path": case.get("path") or "",
        "expect_code": case.get("expect_code"),
        "expect_keyword": case.get("expect_keyword") or "",
        "passed": False,
        "status_code": None,
        "elapsed": 0.0,
        "reason": "",
        "response_snippet": "",
    }
    start = time.perf_counter()
    try:
        key, url, headers, cookies, body, params, timeout = build_request(case)
        result["system"] = key
        resp = requests.request(
            result["method"],
            url,
            headers=headers,
            cookies=cookies,
            params=params,
            json=body if isinstance(body, (dict, list)) else None,
            data=body if isinstance(body, str) else None,
            timeout=timeout,
        )
        result["elapsed"] = round((time.perf_counter() - start) * 1000, 1)
        result["status_code"] = resp.status_code
        result["response_snippet"] = resp.text[:300]
        result["passed"], result["reason"] = check_response(case, resp, result["elapsed"])
    except Exception as exc:  # 单条用例失败不影响其他用例
        result["elapsed"] = round((time.perf_counter() - start) * 1000, 1)
        result["reason"] = f"请求异常: {type(exc).__name__}: {exc}"
    return result


def summarize(results):
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    systems = {}
    for r in results:
        stats = systems.setdefault(
            r["system"],
            {"key": r["system"], "name": SYSTEMS.get(r["system"], {}).get("name", r["system"]),
             "total": 0, "passed": 0, "failed": 0},
        )
        stats["total"] += 1
        stats["passed"] += 1 if r["passed"] else 0

    system_list = []
    for stats in systems.values():
        stats["failed"] = stats["total"] - stats["passed"]
        stats["pass_rate"] = round(stats["passed"] * 100 / stats["total"], 1)
        system_list.append(stats)

    return {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": round(passed * 100 / total, 1) if total else 0.0,
        "duration": round(sum(r["elapsed"] for r in results), 1),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "systems": sorted(system_list, key=lambda s: s["key"]),
    }


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Excel 驱动的接口测试框架")
    parser.add_argument("--cases", default=str(CASES_FILE), help="用例 Excel 路径")
    parser.add_argument("--system", help="只跑指定系统，如 agent / shop")
    parser.add_argument("--output", default=str(REPORT_FILE), help="报告输出路径")
    parser.add_argument("--quiet", action="store_true", help="不输出单条用例日志")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.WARNING if args.quiet else logging.INFO,
        format="%(message)s",
    )

    cases = load_cases(args.cases)
    if args.system:
        cases = [c for c in cases if str(c.get("system", "")).strip() == args.system]
    if not cases:
        print("没有匹配到用例")
        return 1

    results = []
    for case in cases:
        result = run_case(case)
        results.append(result)
        log.info(
            "%s %-8s %-6s %s %sms | %s",
            "PASS" if result["passed"] else "FAIL",
            result["id"],
            result["method"],
            result["path"],
            result["elapsed"],
            result["reason"],
        )

    summary = summarize(results)
    from report import generate_report

    generate_report(summary, results, Path(args.output))
    print(f"执行完成: {summary['passed']}/{summary['total']} 通过, "
          f"通过率 {summary['pass_rate']}%, 总耗时 {summary['duration']}ms")
    print(f"报告: {args.output}")
    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
