from __future__ import annotations

import json
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler
from pathlib import Path


SNAPSHOT_PATH = Path(__file__).with_name("fund_snapshot.json")
MAX_BODY = 32 * 1024
MODELS = {"deepseek-chat", "deepseek-reasoner"}
SYSTEM_PROMPT = """你是严谨的中国公募基金研究助理。只能基于用户提供的数据分析，不承诺收益，不编造基金经理、市场观点或实时行情。输出中文，先给结论，再写数据依据、优势、风险和适合的风险偏好。必须说明历史业绩不代表未来表现。"""


def load_fund(code: str) -> dict | None:
    snapshot = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    return next((f for f in snapshot.get("funds", []) if str(f.get("code")) == code), None)


def call_deepseek(api_key: str, model: str, fund: dict) -> str:
    prompt = (
        "请评价这只基金近五个完整年度的风险收益特征，并区分历史事实、量化评价和推断。"
        "引用数字时说明指标口径，特别指出回撤、波动和年度稳定性。\n"
        + json.dumps(fund, ensure_ascii=False, indent=2)
    )
    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.25,
        "stream": False,
    }, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=body,
        method="POST",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
        return payload["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"DeepSeek 请求失败（HTTP {exc.code}）：{detail[:240]}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"无法连接 DeepSeek：{exc.reason}") from exc


def validate(payload: dict) -> tuple[str, str, str, dict]:
    code = str(payload.get("code", "")).strip()
    api_key = str(payload.get("api_key", "")).strip()
    model = str(payload.get("model", "deepseek-chat")).strip()
    if not api_key:
        raise ValueError("请填写 DeepSeek API Key")
    if model not in MODELS:
        raise ValueError("不支持的模型")
    fund = load_fund(code)
    if fund is None:
        raise ValueError("快照中没有这只基金")
    return code, api_key, model, fund


class handler(BaseHTTPRequestHandler):
    def send_json(self, status: int, payload: dict):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.send_json(200, {"ok": True, "service": "fund-insight-deepseek"})

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                raise ValueError("请求大小不合法")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            _, api_key, model, fund = validate(payload)
            self.send_json(200, {"result": call_deepseek(api_key, model, fund)})
        except (ValueError, json.JSONDecodeError) as exc:
            self.send_json(400, {"error": str(exc)})
        except Exception as exc:
            self.send_json(502, {"error": str(exc)})
