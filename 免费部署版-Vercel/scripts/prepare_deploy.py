from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from portable_html import build_portable_html  # noqa: E402


def summarize_fund(fund: dict) -> dict:
    years = [
        {k: item.get(k) for k in ("year", "return", "sharpe", "max_drawdown", "volatility", "observations")}
        for item in fund.get("years", [])
    ]
    ytd = fund.get("ytd") or {}
    return {
        "code": fund.get("code"),
        "name": fund.get("name"),
        "five_year_avg": fund.get("five_year_avg"),
        "years": years,
        "ytd": {k: ytd.get(k) for k in ("label", "return", "sharpe", "max_drawdown", "volatility", "observations")},
        "scale": fund.get("scale"),
        "manager": fund.get("manager"),
        "manager_note": fund.get("manager_note"),
        "manager_score": fund.get("manager_score"),
        "style": fund.get("style"),
        "score": fund.get("score"),
        "score_parts": fund.get("score_parts"),
    }


def main():
    data_dir = ROOT / "data"
    snapshot = json.loads((data_dir / "fund_snapshot.json").read_text(encoding="utf-8"))
    opinions = json.loads((data_dir / "opinions.json").read_text(encoding="utf-8"))
    build_portable_html(snapshot, ROOT / "index.html", opinions)
    api_snapshot = {
        "updated_at": snapshot.get("updated_at"),
        "funds": [summarize_fund(f) for f in snapshot.get("funds", [])[:20]],
    }
    (ROOT / "api" / "fund_snapshot.json").write_text(
        json.dumps(api_snapshot, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
    )
    print(f"部署文件已生成：{len(api_snapshot['funds'])} 只基金")


if __name__ == "__main__":
    main()
