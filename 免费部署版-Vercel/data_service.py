"""Eastmoney public-page adapter with a persistent JSON cache.

The endpoints used here are public website interfaces, not an official SLA-backed API.
Failures are therefore isolated and the last successful snapshot is retained.
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timezone, timedelta
from pathlib import Path

from analytics import calculate_metrics, calendar_breakdown, five_year_slice, score_funds
from portable_html import build_portable_html


UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FundInsight/1.0"


class FundDataService:
    def __init__(self, data_dir: Path):
        self.data_dir = data_dir
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.snapshot_path = data_dir / "fund_snapshot.json"

    @staticmethod
    def _get(url: str, referer: str = "https://fund.eastmoney.com/", timeout: int = 20) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
        return raw.decode("utf-8-sig", errors="replace")

    def ranking_candidates(self, limit: int = 120) -> list[dict]:
        end = date.today()
        start = end - timedelta(days=365 * 5 + 5)
        params = {
            "op": "ph", "dt": "kf", "ft": "all", "rs": "", "gs": "0",
            "sc": "5nzf", "st": "desc", "sd": start.isoformat(), "ed": end.isoformat(),
            "qdii": "", "tabSubtype": ",,,,,", "pi": "1", "pn": str(limit), "dx": "1",
            "v": str(int(time.time() * 1000)),
        }
        url = "https://fund.eastmoney.com/data/rankhandler.aspx?" + urllib.parse.urlencode(params)
        text = self._get(url)
        match = re.search(r"datas\s*:\s*(\[.*?\])\s*,\s*allRecords", text, re.S)
        if not match:
            match = re.search(r"datas\s*:\s*(\[.*?\])", text, re.S)
        if not match:
            raise RuntimeError("基金排行接口返回格式发生变化")
        rows = json.loads(match.group(1))
        result, seen = [], set()
        for row in rows:
            cols = row.split(",")
            if len(cols) >= 2 and re.fullmatch(r"\d{6}", cols[0]):
                # Avoid filling Top20 with A/C/E/I share classes of the same strategy.
                canonical = re.sub(r"(?:[A-Z]|[A-Z]类|人民币|美元.*)$", "", cols[1]).strip()
                if canonical not in seen:
                    seen.add(canonical)
                    result.append({"code": cols[0], "name": cols[1]})
        if not result:
            raise RuntimeError("未取得基金候选列表")
        return result

    def history(self, code: str) -> list[dict]:
        # The paged API currently caps responses at 20 rows. The public chart payload
        # contains the full adjusted NAV series in a single response.
        text = self._get(f"https://fund.eastmoney.com/pingzhongdata/{code}.js")
        return self._history_from_text(text)

    def _history_from_text(self, text: str) -> list[dict]:
        rows = self._js_var(text, "Data_netWorthTrend") or []
        points = []
        for row in rows:
            value = row.get("y")
            stamp = row.get("x")
            if value and stamp:
                try:
                    day = datetime.fromtimestamp(float(stamp) / 1000, tz=timezone.utc).date().isoformat()
                    points.append({"date": day, "value": float(value)})
                except (TypeError, ValueError):
                    pass
        return sorted(points, key=lambda p: p["date"])

    @staticmethod
    def _js_var(text: str, name: str):
        match = re.search(rf"var\s+{re.escape(name)}\s*=\s*(.*?);", text, re.S)
        if not match:
            return None
        value = match.group(1).strip()
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value.strip('"')

    def metadata(self, code: str) -> dict:
        text = self._get(f"https://fund.eastmoney.com/pingzhongdata/{code}.js")
        return self._metadata_from_text(code, text)

    def _metadata_from_text(self, code: str, text: str) -> dict:
        name = self._js_var(text, "fS_name") or code
        managers = self._js_var(text, "Data_currentFundManager") or []
        manager_name, manager_score, manager_note = "未知", 60.0, "暂无经理数据"
        if isinstance(managers, list) and managers:
            item = managers[0]
            manager_name = item.get("name", "未知")
            star = float(item.get("star") or 3)
            work_time = str(item.get("workTime") or "")
            manager_score = min(100, 45 + star * 8 + (8 if work_time else 0))
            manager_note = f"{manager_name}；从业/任职 {work_time or '未知'}；平台星级 {star:g}"

        scale_obj = self._js_var(text, "Data_fluctuationScale") or {}
        scale = 0.0
        if isinstance(scale_obj, dict):
            series = scale_obj.get("series") or []
            for item in series:
                if isinstance(item, dict) and "y" in item:
                    try:
                        scale = float(item["y"])
                    except (ValueError, TypeError):
                        pass
                elif isinstance(item, dict):
                    data = item.get("data") or []
                    if data:
                        try:
                            last = data[-1].get("y", data[-1]) if isinstance(data[-1], dict) else data[-1]
                            scale = float(last)
                        except (ValueError, TypeError):
                            pass

        positions = self._js_var(text, "Data_assetAllocation") or {}
        style = self.infer_style(name, positions)
        return {
            "name": name, "manager": manager_name, "manager_score": manager_score,
            "manager_note": manager_note, "scale": scale, "style": style,
        }

    @staticmethod
    def infer_style(name: str, allocation: dict) -> str:
        labels = ((allocation or {}).get("series") or []) if isinstance(allocation, dict) else []
        if any(x in name for x in ("债", "纯债", "信用")):
            return "固收/债券"
        if any(x in name for x in ("指数", "ETF", "联接")):
            return "指数/被动"
        if any(x in name for x in ("价值", "红利", "低波")):
            return "价值/红利"
        if any(x in name for x in ("成长", "科技", "创新", "数字")):
            return "成长/科技"
        if any(x in name for x in ("消费", "医药", "新能源", "军工", "资源")):
            return "行业主题"
        if labels:
            return "主动配置"
        return "均衡/其他"

    def update(self, progress=None, candidate_limit: int = 120) -> list[dict]:
        candidates = self.ranking_candidates(candidate_limit)
        funds, errors = [], []
        for index, item in enumerate(candidates, 1):
            if progress:
                progress(index, len(candidates), f"正在分析 {item['code']} {item['name']}")
            try:
                text = self._get(f"https://fund.eastmoney.com/pingzhongdata/{item['code']}.js")
                all_points = self._history_from_text(text)
                points = five_year_slice(all_points)
                metrics = calculate_metrics(points)
                calendar = calendar_breakdown(all_points)
                meta = self._metadata_from_text(item["code"], text)
                base = points[0]["value"]
                sampled = points[::5]
                if sampled[-1] != points[-1]:
                    sampled.append(points[-1])
                nav_series = [{"date": p["date"], "value": round(p["value"] / base * 100, 4)} for p in sampled]
                funds.append({"code": item["code"], **meta, **metrics, **calendar, "nav_series": nav_series})
            except Exception as exc:
                errors.append(f"{item['code']}: {exc}")
            time.sleep(0.04)
        ranked = score_funds(funds)
        snapshot = {
            "updated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "candidate_count": len(candidates), "success_count": len(ranked),
            "errors": errors[:30], "funds": ranked,
        }
        self.snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")
        opinions_path = self.data_dir / "opinions.json"
        try:
            opinions = json.loads(opinions_path.read_text(encoding="utf-8")) if opinions_path.exists() else None
            build_portable_html(snapshot, self.data_dir.parent / "基金分析网页版.html", opinions)
        except Exception:
            pass
        return ranked

    def load_snapshot(self) -> dict:
        if not self.snapshot_path.exists():
            return {"updated_at": "尚未更新", "funds": []}
        return json.loads(self.snapshot_path.read_text(encoding="utf-8"))
