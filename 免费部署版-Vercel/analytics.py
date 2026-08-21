"""Fund performance calculations using only the Python standard library."""

from __future__ import annotations

import math
import statistics
from datetime import date, datetime, timedelta


def five_year_slice(points: list[dict], years: int = 5) -> list[dict]:
    if not points:
        return []
    cutoff = date.today() - timedelta(days=365 * years + 3)
    selected = [p for p in points if datetime.strptime(p["date"], "%Y-%m-%d").date() >= cutoff]
    return selected or points


def calculate_metrics(points: list[dict], risk_free_rate: float = 0.02) -> dict:
    """Calculate annualized return, Sharpe ratio and maximum drawdown.

    NAV points must be ascending and use cumulative/reinstated NAV when available.
    """
    points = sorted(points, key=lambda p: p["date"])
    if len(points) < 20:
        raise ValueError("有效净值数据不足 20 条")
    values = [float(p["value"]) for p in points if float(p["value"]) > 0]
    if len(values) < 20:
        raise ValueError("有效净值数据不足 20 条")
    d0 = datetime.strptime(points[0]["date"], "%Y-%m-%d").date()
    d1 = datetime.strptime(points[-1]["date"], "%Y-%m-%d").date()
    years = max((d1 - d0).days / 365.25, 1 / 365.25)
    total_return = values[-1] / values[0] - 1
    annual_return = (values[-1] / values[0]) ** (1 / years) - 1

    daily = [values[i] / values[i - 1] - 1 for i in range(1, len(values))]
    volatility = statistics.stdev(daily) * math.sqrt(252) if len(daily) > 1 else 0.0
    sharpe = (annual_return - risk_free_rate) / volatility if volatility > 1e-12 else 0.0

    peak = values[0]
    max_drawdown = 0.0
    for value in values:
        peak = max(peak, value)
        max_drawdown = min(max_drawdown, value / peak - 1)
    return {
        "annual_return": annual_return,
        "total_return": total_return,
        "sharpe": sharpe,
        "max_drawdown": max_drawdown,
        "volatility": volatility,
        "years": years,
        "observations": len(values),
    }


def period_metrics(points: list[dict], start: date, end: date, risk_free_rate: float = 0.02) -> dict | None:
    """Metrics for a calendar period, including the last NAV before start as baseline."""
    ordered = sorted(points, key=lambda p: p["date"])
    baseline = None
    selected = []
    for p in ordered:
        day = datetime.strptime(p["date"], "%Y-%m-%d").date()
        if day < start:
            baseline = p
        elif day <= end:
            selected.append(p)
        elif day > end:
            break
    if baseline:
        selected.insert(0, baseline)
    if len(selected) < 3:
        return None
    values = [float(p["value"]) for p in selected]
    daily = [values[i] / values[i - 1] - 1 for i in range(1, len(values)) if values[i - 1] > 0]
    if not daily:
        return None
    volatility = statistics.stdev(daily) * math.sqrt(252) if len(daily) > 1 else 0.0
    sharpe = ((statistics.mean(daily) - risk_free_rate / 252) / statistics.stdev(daily) * math.sqrt(252)) if len(daily) > 1 and statistics.stdev(daily) > 1e-12 else 0.0
    peak, max_drawdown = values[0], 0.0
    for value in values:
        peak = max(peak, value)
        max_drawdown = min(max_drawdown, value / peak - 1)
    return {
        "return": values[-1] / values[0] - 1,
        "sharpe": sharpe,
        "max_drawdown": max_drawdown,
        "volatility": volatility,
        "observations": len(daily),
        "start_nav_date": selected[0]["date"],
        "end_nav_date": selected[-1]["date"],
    }


def calendar_breakdown(points: list[dict], current_year: int | None = None) -> dict:
    """Five completed calendar years plus current-year YTD, each with monthly detail."""
    today = date.today()
    current_year = current_year or today.year
    years = []
    for year in range(current_year - 5, current_year):
        annual = period_metrics(points, date(year, 1, 1), date(year, 12, 31))
        months = []
        for month in range(1, 13):
            next_month = date(year + (month == 12), 1 if month == 12 else month + 1, 1)
            end = next_month - timedelta(days=1)
            months.append({"month": month, **(period_metrics(points, date(year, month, 1), end) or {})})
        years.append({"year": year, **(annual or {}), "months": months})
    ytd_end = today if current_year == today.year else date(current_year, 12, 31)
    ytd = period_metrics(points, date(current_year, 1, 1), ytd_end) or {}
    ytd_months = []
    for month in range(1, 13):
        start = date(current_year, month, 1)
        if start > ytd_end:
            ytd_months.append({"month": month})
            continue
        next_month = date(current_year + (month == 12), 1 if month == 12 else month + 1, 1)
        end = min(next_month - timedelta(days=1), ytd_end)
        ytd_months.append({"month": month, **(period_metrics(points, start, end) or {})})
    ytd = {"year": current_year, "label": f"{current_year}年至今", **ytd, "months": ytd_months}
    complete = [y for y in years if "return" in y]
    avg = {}
    for key in ("return", "sharpe", "max_drawdown", "volatility"):
        vals = [y[key] for y in complete if key in y]
        avg[key] = statistics.mean(vals) if vals else 0.0
    avg["year_count"] = len(complete)
    return {"years": years, "ytd": ytd, "five_year_avg": avg}


def percentile(values: list[float], value: float, higher_is_better: bool = True) -> float:
    if not values:
        return 50.0
    rank = sum(1 for x in values if x <= value) / len(values) * 100
    return rank if higher_is_better else 100 - rank


def score_funds(funds: list[dict]) -> list[dict]:
    """Transparent composite: return 30, Sharpe 25, drawdown 20, scale 10, manager 15."""
    if not funds:
        return funds
    returns = [f.get("five_year_avg", {}).get("return", f["annual_return"]) for f in funds]
    sharpes = [f.get("five_year_avg", {}).get("sharpe", f["sharpe"]) for f in funds]
    drawdowns = [abs(f.get("five_year_avg", {}).get("max_drawdown", f["max_drawdown"])) for f in funds]
    scales = [math.log1p(max(f.get("scale", 0), 0)) for f in funds]
    manager_scores = [f.get("manager_score", 60) for f in funds]
    for fund in funds:
        avg = fund.get("five_year_avg", {})
        parts = {
            "return": percentile(returns, avg.get("return", fund["annual_return"])),
            "sharpe": percentile(sharpes, avg.get("sharpe", fund["sharpe"])),
            "drawdown": percentile(drawdowns, abs(avg.get("max_drawdown", fund["max_drawdown"])), False),
            "scale": percentile(scales, math.log1p(max(fund.get("scale", 0), 0))),
            "manager": percentile(manager_scores, fund.get("manager_score", 60)),
        }
        fund["score_parts"] = parts
        fund["score"] = round(
            parts["return"] * 0.30
            + parts["sharpe"] * 0.25
            + parts["drawdown"] * 0.20
            + parts["scale"] * 0.10
            + parts["manager"] * 0.15,
            2,
        )
    return sorted(funds, key=lambda f: f["score"], reverse=True)
