from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path

import yfinance as yf

from risk_metrics import (
    calc_risk_adjusted_metrics,
    check_anti_distribution_with_fallback,
    extract_close_and_volume,
    score_universe_40_35_25,
)

WATCHLIST = [
    {"ticker": "00700.HK", "name": "騰訊控股", "sector": "tech"},
    {"ticker": "09988.HK", "name": "阿里巴巴-W", "sector": "tech"},
    {"ticker": "09880.HK", "name": "優必選", "sector": "tech"},
    {"ticker": "01177.HK", "name": "中國生物製藥", "sector": "biotech"},
    {"ticker": "02268.HK", "name": "藥明合聯", "sector": "biotech"},
]


def _safe_num(v, digits: int = 2):
  if v is None:
    return None
  try:
    f = float(v)
    return round(f, digits) if math.isfinite(f) else None
  except (TypeError, ValueError):
    return None


def load_flow_map(flow_path: str = "data/flows_input.json") -> dict[str, dict]:
  p = Path(flow_path)
  if not p.exists():
    return {}
  data = json.loads(p.read_text(encoding="utf-8"))
  rows = data.get("rows", data) if isinstance(data, dict) else data
  out = {}
  for r in rows:
    t = str(r.get("ticker", "")).upper()
    if t:
      out[t] = r
  return out


def main() -> None:
  tickers = [x["ticker"] for x in WATCHLIST]
  flow_map = load_flow_map()
  price_df = yf.download(tickers, period="1y", interval="1d", auto_adjust=False, progress=False)

  records = []
  for item in WATCHLIST:
    t = item["ticker"]
    sector = item["sector"]
    close_s, vol_s = extract_close_and_volume(price_df, ticker=t)
    metrics = calc_risk_adjusted_metrics(close_s, sector=sector)

    fl = flow_map.get(t.upper(), {})
    flow_5d = fl.get("flow_5d")
    flow_20d = fl.get("flow_20d")
    prev_flow_5d = fl.get("prev_flow_5d")

    anti = check_anti_distribution_with_fallback(
        close=close_s,
        volume=vol_s,
        flow_5d=flow_5d,
        flow_20d=flow_20d,
        sector=sector,
        prev_flow_5d=prev_flow_5d,
    )

    records.append({
        "ticker": t,
        "name": item["name"],
        "sector": sector,
        "flow_5d": _safe_num(flow_5d, 2),
        "flow_20d": _safe_num(flow_20d, 2),
        **metrics,
        **anti,
    })

  scored = score_universe_40_35_25(records)
  enriched = []
  for r in scored:
    risk_score = _safe_num(r.get("risk_score_40_35_25"), 2)
    mult = _safe_num(r.get("flow_multiplier"), 2)
    final_score = round(risk_score * mult, 2) if (risk_score is not None and mult is not None) else None
    r["risk_score_40_35_25"] = risk_score
    r["flow_multiplier"] = mult
    r["final_score"] = final_score
    enriched.append(r)

  enriched.sort(
      key=lambda x: (
          x["final_score"] is None,
          -(x["final_score"] if x["final_score"] is not None else -1e9),
      )
  )

  out_path = Path("data/latest.json")
  out_path.parent.mkdir(parents=True, exist_ok=True)
  payload = {
      "updated_at": datetime.now(timezone.utc).isoformat(),
      "rows": enriched,
  }
  out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
  main()
