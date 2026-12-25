from __future__ import annotations

import csv
import io
import json
import math
import re
import time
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

FLOW_SOURCES = [
    "https://gtong814.github.io/hk-ccass-dashboard2/data/latest.json",
    "https://gtong814.github.io/hk-ccass-dashboard2/latest.json",
    "https://gtong814.github.io/hk-flow-dashboard/data/quotes.json",
    "https://gtong814.github.io/hk-flow-dashboard/data/latest.json",
    "https://gtong814.github.io/hk-breakout-resonance-dashboard/data/radar_flows.json",
]

QUOTE_FALLBACK_SOURCES = [
    "https://gtong814.github.io/hk-flow-dashboard/data/quotes.json",
    "https://gtong814.github.io/hk-robotics-dashboard/data/latest.json",
    "https://gtong814.github.io/hsbio-dashboard/data/latest.json",
]

FALLBACK_WATCHLIST = [
    {"ticker": "00700.HK", "name": "騰訊控股", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "09988.HK", "name": "阿里巴巴-W", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "09880.HK", "name": "優必選", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "01177.HK", "name": "中國生物製藥", "sector": "biotech", "sources": ["fallback"]},
    {"ticker": "02268.HK", "name": "藥明合聯", "sector": "biotech", "sources": ["fallback"]},
]


def _is_valid_num(x: object) -> bool:
  if x is None or isinstance(x, bool):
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
      for key in ("rows", "stocks", "items", "data", "quotes"):
        val = data.get(key)
        if isinstance(val, list):
          return [x for x in val if isinstance(x, dict)]
        if isinstance(val, dict):
          out = []
          for k, v in val.items():
            if isinstance(v, dict):
              row = dict(v)
              row.setdefault("ticker", k)
              out.append(row)
          if out:
            return out
  except json.JSONDecodeError:
    pass
  try:
    return [dict(row) for row in csv.DictReader(io.StringIO(text))]
  except csv.Error:
    return []


def _pick_flow(row: dict, keys: tuple[str, ...]):
  for k in keys:
    if k in row and _is_valid_num(row[k]):
      return float(row[k])
  return None


def load_external_flow_map(cache_path: str = "data/flows_cache.json") -> dict[str, dict]:
  flow_map: dict[str, dict] = {}
  loaded_any_remote = False

  for url in FLOW_SOURCES:
    raw = _fetch_text(url)
    if not raw:
      continue
    rows = _parse_rows_from_payload(raw)
    if not rows:
      continue
    matched_in_url = 0
    for r in rows:
      t = normalize_hk_ticker(r.get("ticker") or r.get("code") or r.get("symbol"))
      if not t:
        continue
      f5 = _pick_flow(r, ("flow_5d", "Flow5", "flow5", "north_flow_5d", "southbound_5d"))
      f20 = _pick_flow(r, ("flow_20d", "Flow20", "flow20", "north_flow_20d", "southbound_20d"))
      prev_f5 = _pick_flow(r, ("prev_flow_5d", "Flow5_prev"))
      if f5 is not None or f20 is not None:
        matched_in_url += 1
      entry = flow_map.setdefault(t, {"flow_5d": None, "flow_20d": None, "prev_flow_5d": None})
      if entry["flow_5d"] is None and f5 is not None:
        entry["flow_5d"] = f5
      if entry["flow_20d"] is None and f20 is not None:
        entry["flow_20d"] = f20
      if entry["prev_flow_5d"] is None and prev_f5 is not None:
        entry["prev_flow_5d"] = prev_f5
    if matched_in_url > 0:
      loaded_any_remote = True

  local_input = Path("data/flows_input.json")
  if local_input.exists():
    try:
      data = json.loads(local_input.read_text(encoding="utf-8"))
      rows = data.get("rows", data) if isinstance(data, dict) else data
      for r in rows:
        if not isinstance(r, dict):
          continue
        t = normalize_hk_ticker(r.get("ticker") or r.get("code") or r.get("symbol"))
        if not t:
          continue
        entry = flow_map.setdefault(t, {"flow_5d": None, "flow_20d": None, "prev_flow_5d": None})
        f5 = _pick_flow(r, ("flow_5d", "Flow5", "flow5"))
        f20 = _pick_flow(r, ("flow_20d", "Flow20", "flow20"))
        if f5 is not None:
          entry["flow_5d"] = f5
        if f20 is not None:
          entry["flow_20d"] = f20
    except Exception:
      pass

  cache_file = Path(cache_path)
  if loaded_any_remote and flow_map:
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(flow_map, ensure_ascii=False, indent=2), encoding="utf-8")
  elif cache_file.exists():
    try:
      cached = json.loads(cache_file.read_text(encoding="utf-8"))
      for t, val in cached.items():
        if t not in flow_map and isinstance(val, dict):
          flow_map[t] = val
    except Exception:
      pass

  return flow_map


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
      flow_5d = _pick_flow(row, ("flow_5d", "Flow5", "flow5"))
      flow_20d = _pick_flow(row, ("flow_20d", "Flow20", "flow20"))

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


def extract_close_and_volume(df: pd.DataFrame, ticker: str) -> tuple[pd.Series, pd.Series]:
  if df is None or df.empty:
    return pd.Series(dtype=float), pd.Series(dtype=float)

  alt_tickers = [ticker, ticker.lstrip("0"), ticker.replace(".HK", "")]
  if isinstance(df.columns, pd.MultiIndex):
    lvl0 = df.columns.get_level_values(0)
    close_s = pd.Series(dtype=float)
    vol_s = pd.Series(dtype=float)
    if "Close" in lvl0:
      sub = df["Close"]
      if isinstance(sub, pd.DataFrame):
        matched = next((c for c in alt_tickers if c in sub.columns), None)
        close_s = sub[matched] if matched else sub.iloc[:, 0]
      else:
        close_s = sub
    if "Volume" in lvl0:
      sub_v = df["Volume"]
      if isinstance(sub_v, pd.DataFrame):
        matched_v = next((c for c in alt_tickers if c in sub_v.columns), None)
        vol_s = sub_v[matched_v] if matched_v else sub_v.iloc[:, 0]
      else:
        vol_s = sub_v
  else:
    col = "Close" if "Close" in df.columns else ("Adj Close" if "Adj Close" in df.columns else None)
    close_s = df[col] if col else pd.Series(dtype=float)
    vol_s = df["Volume"] if "Volume" in df.columns else pd.Series(dtype=float)

  close_s = pd.to_numeric(close_s, errors="coerce").dropna()
  vol_s = pd.to_numeric(vol_s, errors="coerce").reindex(close_s.index).fillna(0.0)
  return close_s, vol_s


def fetch_prices_with_fallback(tickers: list[str]) -> dict[str, tuple[pd.Series, pd.Series]]:
  results: dict[str, tuple[pd.Series, pd.Series]] = {}
  try:
    bulk_df = yf.download(
        tickers,
        period="1y",
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=False,
    )
    for t in tickers:
      c, v = extract_close_and_volume(bulk_df, t)
      results[t] = (c, v)
  except Exception:
    for t in tickers:
      results[t] = (pd.Series(dtype=float), pd.Series(dtype=float))

  missing = [t for t, (c, _) in results.items() if len(c) < 25]
  for t in missing:
    for attempt in range(2):
      try:
        hist = yf.Ticker(t).history(period="1y", interval="1d", auto_adjust=False)
        c, v = extract_close_and_volume(hist, t)
        if len(c) >= 25:
          results[t] = (c, v)
          break
      except Exception:
        time.sleep(0.4 * (attempt + 1))

  # 最後備援：從現有 Dashboard JSON 拎單點／近況收市價作合成序列（僅防全空）
  still_missing = [t for t, (c, _) in results.items() if len(c) < 25]
  if still_missing:
    quote_map: dict[str, float] = {}
    for url in QUOTE_FALLBACK_SOURCES:
      raw = _fetch_text(url)
      if not raw:
        continue
      for r in _parse_rows_from_payload(raw):
        t_norm = normalize_hk_ticker(r.get("ticker") or r.get("code") or r.get("symbol"))
        if not t_norm:
          continue
        for k in ("price", "close", "last", "spot"):
          if _is_valid_num(r.get(k)) and float(r[k]) > 0:
            quote_map.setdefault(t_norm, float(r[k]))
            break
    for t in still_missing:
      px = quote_map.get(t)
      if px is not None:
        idx = pd.date_range(end=datetime.now(timezone.utc).date(), periods=30, freq="B")
        results[t] = (pd.Series([px] * len(idx), index=idx), pd.Series([0.0] * len(idx), index=idx))

  return results


def calc_metrics_adaptive(close_s: pd.Series, sector: str, rf_annual: float = 0.035) -> dict:
  s = pd.to_numeric(close_s, errors="coerce").dropna()
  n = len(s)
  if n < 25:
    return {
        "sharpe_60d": None,
        "sortino_60d": None,
        "calmar_120d": None,
        "bars_count": n,
        "has_metrics": False,
        "hard_pass": False,
    }

  ret = s.pct_change().dropna()
  excess = ret - (rf_annual / 252.0)

  w_s = min(60, max(15, len(excess)))
  r_mean_s = excess.rolling(w_s).mean().iloc[-1]
  r_std_s = ret.rolling(w_s).std(ddof=1).iloc[-1]
  sharpe = float((r_mean_s / r_std_s) * np.sqrt(252)) if r_std_s and r_std_s > 0 else 0.0

  down_sq = np.where(excess < 0, excess**2, 0.0)
  down_dev = np.sqrt(pd.Series(down_sq, index=excess.index).rolling(w_s).mean().iloc[-1])
  sortino = float((r_mean_s / down_dev) * np.sqrt(252)) if down_dev and down_dev > 0 else 0.0

  w_c = min(120, n - 1)
  sub = s.iloc[-w_c:]
  peak = sub.cummax()
  max_dd = float(abs(((sub - peak) / peak).min()))
  ann_ret = float((sub.iloc[-1] / sub.iloc[0]) ** (252 / w_c) - 1.0)
  calmar = float(ann_ret / max_dd) if max_dd > 1e-6 else 0.0

  is_bio = any(k in sector.lower() for k in ("bio", "med", "pharma"))
  th_c, th_so, th_sh, th_d = (1.2, 1.5, 0.8, 0.5) if is_bio else (1.5, 1.8, 1.0, 0.4)
  diff = sortino - sharpe
  hard_pass = bool(calmar >= th_c and sortino >= th_so and sharpe >= th_sh and diff >= th_d)

  return {
      "sharpe_60d": _safe_num(sharpe, 4),
      "sortino_60d": _safe_num(sortino, 4),
      "calmar_120d": _safe_num(calmar, 4),
      "bars_count": n,
      "has_metrics": True,
      "hard_pass": hard_pass,
  }


def check_anti_dist(close_s: pd.Series, vol_s: pd.Series, flow_5d, flow_20d, sector: str) -> dict:
  has_f5, has_f20 = _is_valid_num(flow_5d), _is_valid_num(flow_20d)
  if has_f5 and has_f20:
    flow_status, base_mult, min_vol = "OK", 1.00, 1.4
  elif has_f5 or has_f20:
    flow_status, base_mult, min_vol = "PARTIAL", 0.92, 1.5
  else:
    flow_status, base_mult, min_vol = "NA", 0.85, 1.6

  flow_fail = False
  if flow_status == "OK":
    if not (float(flow_5d) > 0 and float(flow_20d) > 0):
      flow_fail = True
  elif flow_status == "PARTIAL":
    avail = float(flow_5d) if has_f5 else float(flow_20d)
    if avail <= 0:
      flow_fail = True

  mult = 0.70 if flow_fail else base_mult
  if len(close_s) < 25 or len(vol_s) < 10:
    return {"anti_dist_pass": False, "flow_status": flow_status, "flow_multiplier": mult}

  c_now = float(close_s.iloc[-1])
  ma20 = float(close_s.rolling(min(20, len(close_s))).mean().iloc[-1])
  w50 = min(50, len(close_s))
  ma50_s = close_s.rolling(w50).mean()
  ma50 = float(ma50_s.iloc[-1])
  ma50_prev = float(ma50_s.iloc[-min(6, len(ma50_s.dropna()))]) if len(ma50_s.dropna()) >= 2 else ma50
  ma150 = float(close_s.rolling(min(150, len(close_s))).mean().iloc[-1])
  vol_ma = float(vol_s.rolling(min(20, len(vol_s))).mean().iloc[-1])
  vol_ratio = float(vol_s.iloc[-1] / vol_ma) if vol_ma > 0 else 0.0

  is_bio = any(k in sector.lower() for k in ("bio", "med", "pharma"))
  ext_20 = (c_now - ma20) / ma20 if ma20 > 0 else 999.0

  tech_ok = (
      (c_now > ma50 > ma150)
      and (ma50 >= ma50_prev)
      and (c_now >= ma20 * 0.99)
      and (ext_20 <= (0.25 if is_bio else 0.18))
      and (vol_ratio >= min_vol)
  )
  return {
      "anti_dist_pass": bool(tech_ok and not flow_fail),
      "flow_status": flow_status,
      "flow_multiplier": mult,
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
  flow_map = load_external_flow_map()
  tickers = [x["ticker"] for x in watchlist]
  price_map = fetch_prices_with_fallback(tickers)

  records = []
  for item in watchlist:
    t = item["ticker"]
    sector = item["sector"]
    fl = flow_map.get(t, {})
    flow_5d = fl.get("flow_5d") if fl.get("flow_5d") is not None else item.get("flow_5d")
    flow_20d = fl.get("flow_20d") if fl.get("flow_20d") is not None else item.get("flow_20d")

    close_s, vol_s = price_map.get(t, (pd.Series(dtype=float), pd.Series(dtype=float)))
    metrics = calc_metrics_adaptive(close_s, sector)
    anti = check_anti_dist(close_s, vol_s, flow_5d, flow_20d, sector)

    records.append({
        "ticker": t,
        "name": item["name"],
        "sector": sector,
        "sources": item.get("sources", []),
        "source_label": "+".join(item.get("sources", [])),
        "flow_5d": _safe_num(flow_5d, 2),
        "flow_20d": _safe_num(flow_20d, 2),
        **metrics,
        **anti,
    })

  df = pd.DataFrame(records)
  df["risk_score_40_35_25"] = np.nan

  valid_mask = df["has_metrics"] == True
  if valid_mask.any():
    valid_df = df.loc[valid_mask].copy()
    valid_df["z_c"] = 0.0
    valid_df["z_so"] = 0.0
    valid_df["z_sh"] = 0.0
    for _, grp in valid_df.groupby("sector", dropna=False):
      idx = grp.index
      valid_df.loc[idx, "z_c"] = _robust_z(pd.to_numeric(grp["calmar_120d"], errors="coerce"))
      valid_df.loc[idx, "z_so"] = _robust_z(pd.to_numeric(grp["sortino_60d"], errors="coerce"))
      valid_df.loc[idx, "z_sh"] = _robust_z(pd.to_numeric(grp["sharpe_60d"], errors="coerce"))
    raw = 0.40 * valid_df["z_c"] + 0.35 * valid_df["z_so"] + 0.25 * valid_df["z_sh"]
    df.loc[valid_mask, "risk_score_40_35_25"] = (100.0 / (1.0 + np.exp(-raw))).round(2)

  rows = []
  for r in df.to_dict(orient="records"):
    rs = _safe_num(r.get("risk_score_40_35_25"), 2)
    mult = _safe_num(r.get("flow_multiplier"), 2)
    r["risk_score_40_35_25"] = rs
    r["flow_multiplier"] = mult
    r["final_score"] = round(rs * mult, 2) if (rs is not None and mult is not None) else None
    rows.append(r)

  rows.sort(
      key=lambda x: (
          x["final_score"] is None,
          -(x["final_score"] if x["final_score"] is not None else -1e9),
      )
  )

  bars_ok_count = sum(1 for x in rows if (x.get("bars_count") or 0) >= 25)
  flow_matched_count = sum(1 for x in rows if x.get("flow_status") == "OK")
  print(f"universe={len(rows)} bars_ok={bars_ok_count} flow_ok={flow_matched_count}")

  out_path = Path("data/latest.json")
  out_path.parent.mkdir(parents=True, exist_ok=True)
  payload = {
      "updated_at": datetime.now(timezone.utc).isoformat(),
      "universe_count": len(rows),
      "bars_ok_count": bars_ok_count,
      "flow_matched_count": flow_matched_count,
      "rows": rows,
  }
  out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
  main()
