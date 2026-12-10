# 接口自动化测试框架

[![CI](https://github.com/huangke830/api-test-framework/actions/workflows/ci.yml/badge.svg)](https://github.com/huangke830/api-test-framework/actions/workflows/ci.yml)

配置驱动的接口测试框架：用例写在 Excel 里，框架自动发请求、做断言、生成 HTML 报告，失败时返回非 0 退出码，可直接接入 CI。新增用例不改代码，新增被测系统不改执行引擎。

## 功能

- **Excel 驱动**：一行一条用例，不写代码也能加用例
- **多系统**：一个 Excel 管多个被测系统，用 `system` 列区分
- **断言**：状态码（支持白名单）+ 响应关键字 + 反向关键字 + JSON 字段（点号路径与 JSONPath）+ 单条耗时上限
- **数据驱动**：`datasets` 列让一条用例带多组数据执行，相当于 pytest 的 parametrize
- **报告**：通过率、按系统统计、失败分类环图、完整响应与请求体、历史趋势
- **CI**：内置 GitHub Actions 工作流，失败退出码非 0，报告作为构建产物上传
- **Mock**：内置本地 Mock 服务，CI 和无外网环境也能运行

## 目录结构

```
api-test-framework/
├── config.py              被测系统配置（base_url / headers / cookies / timeout）
├── cases.xlsx             用例配置，一行一条
├── runner.py              执行引擎：读 Excel、发请求、断言、汇总
├── report.py              报告生成器：把执行结果渲染成 HTML
├── templates/report.html  报告模板
├── mock_server.py         本地 Mock 服务，供 CI / 离线演示
├── reports/               运行产物：report.html 与 history/（趋势数据 + 按时间归档的报告）
├── requirements.txt       依赖
└── .github/workflows/ci.yml
```

## 快速开始

```bash
python -m venv .venv
source .venv/Scripts/activate      # Windows Git Bash；PowerShell 用 .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python runner.py                   # 跑全部用例
python runner.py --system agent    # 只跑某个系统
```

报告输出到 `reports/report.html`，失败时退出码为 1。

## 用例配置

`cases.xlsx` 每列含义：

| 列 | 必填 | 说明 | 示例 |
|---|---|---|---|
| `id` | 是 | 用例编号 | TC-001 |
| `title` | 否 | 用例标题 | 健康检查 |
| `system` | 是 | 被测系统 key（见 config.py） | agent |
| `method` | 是 | HTTP 方法 | GET / POST |
| `path` | 是 | 接口路径 | /api/health |
| `body` | 否 | 请求体，JSON 字符串 | {"resume": "..."} |
| `expect_code` | 是 | 预期状态码，可写白名单，如 200/201（分隔符可用竖线、逗号或空格） | 200 |
| `expect_keyword` | 否 | 响应中应包含的关键字，大小写敏感，留空只校验状态码 | ok |

可选列（需要时在 Excel 里加列头即可）：

| 列 | 说明 |
|---|---|
| `params` | 查询参数，JSON 字符串，如 `{"status":"available"}` |
| `headers` | 用例级请求头，JSON 字符串，会覆盖系统级同名头 |
| `expect_fields` | 精确断言响应字段，键支持点号路径或 JSONPath（`$` 开头），如 `{"skills": [], "$.detail[0].type": "missing"}` |
| `expect_absent` | 响应中不允许出现的内容，多个用逗号分隔，如 `Traceback` |
| `max_ms` | 单条用例耗时上限（毫秒），超过即失败，如 `500` |
| `datasets` | 参数化数据集，JSON 数组；每项覆盖本行字段（`body`、`params`、`expect_*` 等），展开成 `id#1`、`id#2` 多条执行 |

> 关键字断言是子串匹配，容易误判；重要用例建议加 `expect_fields` 做精确断言。`expect_absent` 用来断言“不该出现的东西没出现”，比如堆栈、完整身份证号。

参数化示例，一条用例跑两组数据：

```json
[
  {"body": {"resume": "熟悉 pytest 和 Python"}, "expect_fields": {"skill_count": 2}},
  {"body": {"resume": "本人负责日常巡检"}, "expect_fields": {"skill_count": 0}}
]
```

JSONPath 支持数组下标与过滤表达式，例如 `$.detail[0].type`、`$.items[?(@.status == 'open')].id`；匹配到多个值时按列表比较。

## 断言规则

一条用例按顺序过五道断言，全部通过才算通过：

1. 状态码等于 `expect_code`
1. 状态码落在 `expect_code` 允许的集合里（可写白名单）
2. 响应文本包含 `expect_keyword`（留空跳过）
3. 响应文本不含 `expect_absent` 中的任意一项（留空跳过）
4. `expect_fields` 中每个路径的值与期望相等，点号路径与 JSONPath 都支持（留空跳过）
5. 耗时不超过 `max_ms`（留空跳过）

失败时会记下失败分类（状态码不符、关键字缺失、字段不符、耗时超标、超时、请求异常、配置错误等）、请求 URL、请求体和完整响应，报告里直接展开就能定位是哪一类问题。

## 用例覆盖

`cases.xlsx` 目前 24 条 agent 用例，按测试设计方法分组：

| 分组 | 用例 | 设计方法 |
|---|---|---|
| 冒烟 | TC-001 ~ TC-004、TC-007 | 主流程正向 + 异常路径 |
| 契约校验 | TC-008 ~ TC-012 | 参数缺失、空值、类型错误、请求体结构错误、方法不允许 |
| 业务规则 | TC-013 ~ TC-016 | 分数校验规则 + 边界值（0/10/11） |
| 解析语义 | TC-017 ~ TC-019 | 字段级精确断言、中英文简历、空技能 |
| 安全与健壮 | TC-020 ~ TC-022 | 隐私不回显、注入字符、超长输入 |
| 可观测 | TC-023 ~ TC-024 | 接口文档暴露、插件列表契约、耗时门禁 |


## 多环境与系统切换

- 系统配置在 `config.py` 的 `SYSTEMS` 里；新增系统加一项，Excel 的 `system` 列填对应 key
- `base_url` 支持环境变量覆盖，方便 CI 和切换环境：

```bash
API_BASE_URL_AGENT=http://127.0.0.1:8765 python runner.py --system agent
```

## CI

`.github/workflows/ci.yml` 的流程：启动 `mock_server.py` → 执行 agent 用例 → 上传 HTML 报告。

推送到 GitHub 并开启 Actions 即生效。如果仓库放在 Gitee，把同样两步（启动 mock、执行 `python runner.py --system agent`）搬进 Gitee Go 流水线即可——退出码已经适配。

本地模拟 CI：

```bash
python mock_server.py 8765 &
API_BASE_URL_AGENT=http://127.0.0.1:8765 python runner.py --system agent
```

## 设计说明

- **三层分离**：环境（config.py）、用例（cases.xlsx）、执行（runner.py）、展示（report.py）互不耦合
- **单条隔离**：一条用例异常不会中断整批执行，失败原因写进报告
- **断言统一**：所有用例走同一套判定逻辑，避免每个人写法不同
- **退出码**：有失败返回 1，CI 才能拦住问题

## 已知限制

- 顺序执行，没有并发；性能压测请用 JMeter
- Excel 是二进制文件：git diff 不友好，多人同时修改容易冲突，适合单人维护
- 暂不支持用例间传值（如登录拿 token、上一轮会话 ID）和文件上传
- 没有 `xfail` 机制：已知缺陷若写成失败用例，回归会一直红，所以缺陷单独记单
- 断言不支持正则、JSON Schema 和跨响应对比（如两次请求结果一致性）
- 趋势数据存在本地 `reports/history/runs.jsonl`，CI 每次是新环境，不会跨构建累积

## 和 Postman / JMeter 的定位

Postman/ApiFox 适合人工探索和调试，JMeter 适合性能压测；本框架定位是**无人值守的功能回归**：用例进 git、一条命令执行、失败有退出码、报告可归档，三者互补。
