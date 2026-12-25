from __future__ import annotations

import csv
import io
import json
import math
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

DASHBOARD_SOURCES = [
    {
        "source": "robotics",
        "sector": "tech",
        "urls": [
            "https://gtong814.github.io/hk-robotics-dashboard/data/latest.json",
            "https://gtong814.github.io/hk-robotics-dashboard/latest.json",
            "https://gtong814.github.io/hk-robotics-dashboard/data/watchlist.csv",
        ],
    },
    {
        "source": "hsbio",
        "sector": "biotech",
        "urls": [
            "https://gtong814.github.io/hsbio-dashboard/data/latest.json",
            "https://gtong814.github.io/hsbio-dashboard/latest.json",
            "https://gtong814.github.io/hsbio-dashboard/data/watchlist.csv",
        ],
    },
]

FALLBACK_WATCHLIST = [
    {"ticker": "00700.HK", "name": "騰訊控股", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "09988.HK", "name": "阿里巴巴-W", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "09880.HK", "name": "優必選", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "01177.HK", "name": "中國生物製藥", "sector": "biotech", "sources": ["fallback"]},
    {"ticker": "02268.HK", "name": "藥明合聯", "sector": "biotech", "sources": ["fallback"]},
]


def _is_valid_num(x: object) -> bool:
  if x is None:
    return False
  try:
    return math.isfinite(float(x))
  except (TypeError, ValueError):
    return False


def _safe_num(v, digits: int = 2):
  if not _is_valid_num(v):
    return None
  return round(float(v), digits)


def normalize_hk_ticker(raw: object) -> str | None:
  if raw is None:
    return None
  s = str(raw).strip().upper()
  if not s:
    return None
  m = re.search(r"(\d{1,5})", s.replace(".HK", ""))
  if not m:
    return None
  return f"{m.group(1).zfill(5)}.HK"


def _fetch_text(url: str, timeout: int = 15) -> str | None:
  try:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (GitHubActions-HK-Dashboard)"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
      return resp.read().decode("utf-8", errors="replace")
  except (urllib.error.URLError, TimeoutError, OSError):
    return None


def _parse_rows_from_payload(payload_text: str) -> list[dict]:
  text = payload_text.strip()
  if not text:
    return []
  try:
    data = json.loads(text)
    if isinstance(data, list):
      return [x for x in data if isinstance(x, dict)]
    if isinstance(data, dict):
      for key in ("rows", "stocks", "items", "data"):
        val = data.get(key)
        if isinstance(val, list):
          return [x for x in val if isinstance(x, dict)]
  except json.JSONDecodeError:
    pass
  try:
    return [dict(row) for row in csv.DictReader(io.StringIO(text))]
  except csv.Error:
    return []


def load_merged_watchlist(sources: list[dict] = DASHBOARD_SOURCES) -> list[dict]:
  merged: dict[str, dict] = {}
  for src_cfg in sources:
    source_name = src_cfg["source"]
    default_sector = src_cfg["sector"]
    loaded_rows: list[dict] = []
    for url in src_cfg["urls"]:
      raw_text = _fetch_text(url)
      if not raw_text:
        continue
      parsed = _parse_rows_from_payload(raw_text)
      if parsed:
        loaded_rows = parsed
        break

    for row in loaded_rows:
      raw_ticker = (
          row.get("ticker")
          or row.get("symbol")
          or row.get("code")
          or row.get("hk_code")
      )
      ticker = normalize_hk_ticker(raw_ticker)
      if not ticker:
        continue
      name = (row.get("name") or row.get("name_tc") or row.get("title") or ticker).strip()
      flow_5d = row.get("flow_5d") if row.get("flow_5d") is not None else row.get("Flow5")
      flow_20d = row.get("flow_20d") if row.get("flow_20d") is not None else row.get("Flow20")

      if ticker not in merged:
        merged[ticker] = {
            "ticker": ticker,
            "name": name,
            "sector": default_sector,
            "sources": [source_name],
            "flow_5d": flow_5d,
            "flow_20d": flow_20d,
        }
      else:
        entry = merged[ticker]
        if source_name not in entry["sources"]:
          entry["sources"].append(source_name)
        if entry["name"] == entry["ticker"] and name != ticker:
          entry["name"] = name
        if entry["flow_5d"] is None and flow_5d is not None:
          entry["flow_5d"] = flow_5d
        if entry["flow_20d"] is None and flow_20d is not None:
          entry["flow_20d"] = flow_20d

  return list(merged.values()) if merged else FALLBACK_WATCHLIST


def extract_close_and_volume(
    df: pd.DataFrame, ticker: str
) -> tuple[pd.Series, pd.Series]:
  if df is None or df.empty:
    return pd.Series(dtype=float), pd.Series(dtype=float)
  if isinstance(df.columns, pd.MultiIndex):
    lvl0 = df.columns.get_level_values(0)
    close_s = pd.Series(dtype=float)
    vol_s = pd.Series(dtype=float)
    if "Close" in lvl0:
      sub = df["Close"]
      close_s = sub[ticker] if (isinstance(sub, pd.DataFrame) and ticker in sub.columns) else (
          sub.iloc[:, 0] if isinstance(sub, pd.DataFrame) else sub
      )
    if "Volume" in lvl0:
      sub_v = df["Volume"]
      vol_s = sub_v[ticker] if (isinstance(sub_v, pd.DataFrame) and ticker in sub_v.columns) else (
          sub_v.iloc[:, 0] if isinstance(sub_v, pd.DataFrame) else sub_v
      )
  else:
    col = "Close" if "Close" in df.columns else ("Adj Close" if "Adj Close" in df.columns else None)
    close_s = df[col] if col else pd.Series(dtype=float)
    vol_s = df["Volume"] if "Volume" in df.columns else pd.Series(dtype=float)

  close_s = pd.to_numeric(close_s, errors="coerce").dropna()
  vol_s = pd.to_numeric(vol_s, errors="coerce").reindex(close_s.index).fillna(0.0)
  return close_s, vol_s


def calc_metrics(close_s: pd.Series, sector: str, rf_annual: float = 0.035) -> dict:
  s = pd.to_numeric(close_s, errors="coerce").dropna()
  if len(s) < 125:
    return {
        "sharpe_60d": None,
        "sortino_60d": None,
        "calmar_120d": None,
        "hard_pass": False,
    }
  ret = s.pct_change().dropna()
  excess = ret - (rf_annual / 252.0)

  r_mean_s = excess.rolling(60).mean().iloc[-1]
  r_std_s = ret.rolling(60).std(ddof=1).iloc[-1]
  sharpe = float((r_mean_s / r_std_s) * np.sqrt(252)) if r_std_s and r_std_s > 0 else np.nan

  down_sq = np.where(excess < 0, excess**2, 0.0)
  down_dev = np.sqrt(pd.Series(down_sq, index=excess.index).rolling(60).mean().iloc[-1])
  sortino = float((r_mean_s / down_dev) * np.sqrt(252)) if down_dev and down_dev > 0 else np.nan

  sub = s.iloc[-120:]
  peak = sub.cummax()
  max_dd = float(abs(((sub - peak) / peak).min()))
  ann_ret = float((sub.iloc[-1] / sub.iloc[0]) ** (252 / 120) - 1.0)
  calmar = float(ann_ret / max_dd) if max_dd > 1e-6 else np.nan

  is_bio = any(k in sector.lower() for k in ("bio", "med", "pharma"))
  th_c, th_so, th_sh, th_d = (1.2, 1.5, 0.8, 0.5) if is_bio else (1.5, 1.8, 1.0, 0.4)
  diff = sortino - sharpe if (np.isfinite(sortino) and np.isfinite(sharpe)) else np.nan
  hard_pass = bool(
      np.isfinite(calmar) and np.isfinite(sortino) and np.isfinite(sharpe)
      and calmar >= th_c and sortino >= th_so and sharpe >= th_sh and np.isfinite(diff) and diff >= th_d
  )

  return {
      "sharpe_60d": _safe_num(sharpe, 4),
      "sortino_60d": _safe_num(sortino, 4),
      "calmar_120d": _safe_num(calmar, 4),
      "hard_pass": hard_pass,
  }


def check_anti_dist(close_s: pd.Series, vol_s: pd.Series, flow_5d, flow_20d, sector: str) -> dict:
  has_f5, has_f20 = _is_valid_num(flow_5d), _is_valid_num(flow_20d)
  if has_f5 and has_f20:
    flow_status, mult, min_vol = "OK", 1.00, 1.4
  elif has_f5 or has_f20:
    flow_status, mult, min_vol = "PARTIAL", 0.92, 1.5
  else:
    flow_status, mult, min_vol = "NA", 0.85, 1.6

  if len(close_s) < 150 or len(vol_s) < 20:
    return {"anti_dist_pass": False, "flow_status": flow_status, "flow_multiplier": 0.0}

  c_now = float(close_s.iloc[-1])
  ma20 = float(close_s.rolling(20).mean().iloc[-1])
  ma50_s = close_s.rolling(50).mean()
  ma50 = float(ma50_s.iloc[-1])
  ma50_prev = float(ma50_s.iloc[-6]) if len(ma50_s.dropna()) >= 6 else ma50
  ma150 = float(close_s.rolling(150).mean().iloc[-1])
  vol_ma20 = float(vol_s.rolling(20).mean().iloc[-1])
  vol_ratio = float(vol_s.iloc[-1] / vol_ma20) if vol_ma20 > 0 else 0.0

  is_bio = any(k in sector.lower() for k in ("bio", "med", "pharma"))
  ext_20 = (c_now - ma20) / ma20 if ma20 > 0 else 999.0

  tech_ok = (
      (c_now > ma50 > ma150)
      and (ma50 > ma50_prev)
      and (c_now >= ma20 * 0.99)
      and (ext_20 <= (0.25 if is_bio else 0.18))
      and (vol_ratio >= min_vol)
  )

  flow_fail = False
  if flow_status == "OK":
    if not (float(flow_5d) > 0 and float(flow_20d) > 0):
      flow_fail = True
  elif flow_status == "PARTIAL":
    avail = float(flow_5d) if has_f5 else float(flow_20d)
    if avail <= 0:
      flow_fail = True

  return {
      "anti_dist_pass": bool(tech_ok and not flow_fail),
      "flow_status": flow_status,
      "flow_multiplier": 0.70 if flow_fail else mult,
  }


def _robust_z(s: pd.Series) -> pd.Series:
  med = s.median()
  mad = (s - med).abs().median()
  if pd.isna(mad) or mad == 0:
    std = s.std(ddof=0)
    return pd.Series(0.0, index=s.index) if (pd.isna(std) or std == 0) else (s - s.mean()) / std
  return (s - med) / (1.4826 * mad)


def main() -> None:
  watchlist = load_merged_watchlist()
  tickers = [x["ticker"] for x in watchlist]
  price_df = yf.download(tickers, period="1y", interval="1d", auto_adjust=False, progress=False, threads=True)

  records = []
  for item in watchlist:
    t = item["ticker"]
    sector = item["sector"]
    close_s, vol_s = extract_close_and_volume(price_df, t)
    metrics = calc_metrics(close_s, sector)
    anti = check_anti_dist(close_s, vol_s, item.get("flow_5d"), item.get("flow_20d"), sector)
    records.append({
        "ticker": t,
        "name": item["name"],
        "sector": sector,
        "sources": item.get("sources", []),
        "source_label": "+".join(item.get("sources", [])),
        **metrics,
        **anti,
    })

  df = pd.DataFrame(records)
  df["z_c"] = 0.0
  df["z_so"] = 0.0
  df["z_sh"] = 0.0
  for _, grp in df.groupby("sector", dropna=False):
    idx = grp.index
    df.loc[idx, "z_c"] = _robust_z(pd.to_numeric(grp["calmar_120d"], errors="coerce").fillna(-5.0))
    df.loc[idx, "z_so"] = _robust_z(pd.to_numeric(grp["sortino_60d"], errors="coerce").fillna(-5.0))
    df.loc[idx, "z_sh"] = _robust_z(pd.to_numeric(grp["sharpe_60d"], errors="coerce").fillna(-5.0))

  raw = 0.40 * df["z_c"] + 0.35 * df["z_so"] + 0.25 * df["z_sh"]
  df["risk_score_40_35_25"] = (100.0 / (1.0 + np.exp(-raw))).round(2)

  rows = []
  for r in df.to_dict(orient="records"):
    rs = _safe_num(r.get("risk_score_40_35_25"), 2)
    mult = _safe_num(r.get("flow_multiplier"), 2)
    r["risk_score_40_35_25"] = rs
    r["flow_multiplier"] = mult
    r["final_score"] = round(rs * mult, 2) if (rs is not None and mult is not None) else None
    rows.append(r)

  rows.sort(key=lambda x: (x["final_score"] is None, -(x["final_score"] if x["final_score"] is not None else -1e9)))

  out_path = Path("data/latest.json")
  out_path.parent.mkdir(parents=True, exist_ok=True)
  payload = {
      "updated_at": datetime.now(timezone.utc).isoformat(),
      "universe_count": len(rows),
      "rows": rows,
  }
  out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
  main()
