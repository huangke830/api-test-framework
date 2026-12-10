"""被测系统配置。

新增系统只要在这里加一项，Excel 的 system 列填对应的 key。
base_url 支持用环境变量覆盖，便于 CI 或切换环境：
    API_BASE_URL_AGENT=http://127.0.0.1:8765
"""

SYSTEMS = {
    "shop": {
        "name": "公网商城",
        "base_url": "https://jsp-shop-mall-83bf1.containers.snapdeploy.app",
        "timeout": 30,
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0",
        },
        "cookies": {
            # 冒烟测试用公开接口，无需登录态。
            # 需要登录的接口在这里填 JSESSIONID，例如：
            # "JSESSIONID": "xxxxxxxx",
        },
    },
    "agent": {
        "name": "本地简历评估助手",
        "base_url": "http://127.0.0.1:8000",
        "timeout": 30,
        "headers": {"Content-Type": "application/json"},
        "cookies": {},
    },
}
