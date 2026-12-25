from __future__ import annotations

import csv
import io
import json
import math
import re
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import akshare as ak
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
            "https://gtong814.github.io/hk-trampoline-hsbio-dashboard/data/hsbio_dashboard.json",
            "https://raw.githubusercontent.com/gtong814/hk-trampoline-hsbio-dashboard/main/data/hsbio_dashboard.json",
            "https://gtong814.github.io/hsbio-dashboard/data/latest.json",
        ],
    },
]

FLOW_SOURCES = [
    "https://gtong814.github.io/hk-ccass-dashboard2/data/latest.json",
    "https://raw.githubusercontent.com/gtong814/hk-ccass-dashboard2/main/data/latest.json",
    "https://gtong814.github.io/hk-flow-dashboard/data/quotes.json",
    "https://gtong814.github.io/hk-breakout-resonance-dashboard/data/radar_flows.json",
    "https://gtong814.github.io/hk-ccass-alert/data/history_summary.json",
]

FALLBACK_WATCHLIST = [
    {"ticker": "00700.HK", "name": "騰訊控股", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "09988.HK", "name": "阿里巴巴-W", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "09880.HK", "name": "優必選", "sector": "tech", "sources": ["fallback"]},
    {"ticker": "01177.HK", "name": "中國生物製藥", "sector": "biotech", "sources": ["fallback"]},
    {"ticker": "02268.HK", "name": "藥明合聯", "sector": "biotech", "sources": ["fallback"]},
]


def _parse_num(x: object) -> float | None:
  if x is None or isinstance(x, bool):
    return None
  if isinstance(x, (int, float)):
    return float(x) if math.isfinite(float(x)) else None
  s = str(x).strip()
  if not s or s.lower() in {"nan", "none", "null", "-", "--", "n/a", "na"}:
    return None
  scale = 1.0
  if s.endswith("億"):
    scale = 1e8
    s = s[:-1]
  elif s.endswith("萬"):
    scale = 1e4
    s = s[:-1]
  s = s.replace(",", "").replace("+", "").replace("HK$", "").strip()
  try:
    val = float(s) * scale
    return val if math.isfinite(val) else None
  except ValueError:
    return None


def _safe_num(v, digits: int = 2):
  val = _parse_num(v)
  if val is None:
    return None
  return round(val, digits)


def _sanitize_json(obj):
  if isinstance(obj, float) and not math.isfinite(obj):
    return None
  if isinstance(obj, dict):
    return {k: _sanitize_json(v) for k, v in obj.items()}
  if isinstance(obj, list):
    return [_sanitize_json(v) for v in obj]
  return obj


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


def to_hk_4digit_ticker(ticker_5: str) -> str:
  digits = re.sub(r"\D", "", ticker_5.replace(".HK", ""))
  d4 = digits[-4:].zfill(4) if len(digits) >= 4 else digits.zfill(4)
  return f"{d4}.HK"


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
      for key in ("rows", "stocks", "items", "data", "quotes", "constituents"):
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


def _pick_flow(row: dict, keys: tuple[str, ...]) -> float | None:
  lower_map = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
  for k in keys:
    val = _parse_num(lower_map.get(k.lower()))
    if val is not None:
      return val
  return None


def _pick_ticker(row: dict) -> str | None:
  lower_map = {str(k).strip().lower(): v for k, v in row.items() if k is not None}
  for k in (
      "code_5", "code_4", "ticker", "symbol", "code", "hk_code",
      "stock_code", "ts_code", "secid", "id", "代號", "股票代號",
  ):
    val = lower_map.get(k)
    t = normalize_hk_ticker(val)
    if t:
      return t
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
      t = _pick_ticker(r)
      if not t:
        continue
      f5 = _pick_flow(
          r,
          (
              "north_flow_5d", "flow_5d", "flow5", "flow5d",
              "foreign_flow_5d", "north_5d", "southbound_5d",
              "sb_5d", "sb_chg_5d", "net_5d", "f5",
          ),
      )
      f20 = _pick_flow(
          r,
          (
              "north_flow_20d", "flow_20d", "flow20", "flow20d",
              "foreign_flow_20d", "north_20d", "southbound_20d",
              "sb_20d", "sb_chg_20d", "net_20d", "f20",
              "inst_flow_20d", "inst_20d",
          ),
      )
      prev_f5 = _pick_flow(r, ("prev_flow_5d", "flow5_prev"))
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
    sample_keys = [k for k in rows[0].keys() if k][:12] if rows else []
    print(f"[flow] {url} -> rows={len(rows)} matched={matched_in_url} keys={sample_keys}")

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
    used_url = None
    for url in src_cfg["urls"]:
      raw_text = _fetch_text(url)
      if not raw_text:
        continue
      parsed = _parse_rows_from_payload(raw_text)
      if parsed:
        loaded_rows = parsed
        used_url = url
        break
    sample_keys = [k for k in loaded_rows[0].keys() if k][:12] if loaded_rows else []
    added_in_src = 0

    for row in loaded_rows:
      ticker = _pick_ticker(row)
      if not ticker:
        continue
      name = (
          row.get("name")
          or row.get("name_tc")
          or row.get("title")
          or row.get("stock_name")
          or ticker
      )
      name = str(name).strip()
      flow_5d = _pick_flow(row, ("north_flow_5d", "flow_5d", "flow5"))
      flow_20d = _pick_flow(row, ("north_flow_20d", "flow_20d", "flow20"))

      if ticker not in merged:
        merged[ticker] = {
            "ticker": ticker,
            "name": name,
            "sector": default_sector,
            "sources": [source_name],
            "flow_5d": flow_5d,
            "flow_20d": flow_20d,
        }
        added_in_src += 1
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

    print(
        f"[watchlist] {source_name} -> rows={len(loaded_rows)} added={added_in_src} "
        f"keys={sample_keys} url={used_url}"
    )

  return list(merged.values()) if merged else FALLBACK_WATCHLIST


def extract_close_and_volume(df: pd.DataFrame, ticker: str) -> tuple[pd.Series, pd.Series]:
  if df is None or df.empty:
    return pd.Series(dtype=float), pd.Series(dtype=float)

  alt_tickers = [ticker, to_hk_4digit_ticker(ticker), ticker.lstrip("0"), ticker.replace(".HK", "")]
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


def _fetch_akshare_hk_daily(ticker_5: str, lookback_days: int = 380) -> tuple[pd.Series, pd.Series]:
  code5 = re.sub(r"\D", "", ticker_5.replace(".HK", "")).zfill(5)
  end_dt = datetime.now(timezone.utc).date()
  start_dt = end_dt - timedelta(days=lookback_days)

  try:
    df = ak.stock_hk_daily(symbol=code5, adjust="qfq")
    if df is not None and not df.empty:
      date_col = "date" if "date" in df.columns else ("日期" if "日期" in df.columns else None)
      close_col = "close" if "close" in df.columns else ("收盤" if "收盤" in df.columns else None)
      vol_col = "volume" if "volume" in df.columns else ("成交量" if "成交量" in df.columns else None)
      if date_col and close_col:
        sub = df.copy()
        sub[date_col] = pd.to_datetime(sub[date_col], errors="coerce")
        sub = sub.dropna(subset=[date_col]).sort_values(date_col)
        sub = sub[sub[date_col].dt.date >= start_dt]
        close_s = pd.to_numeric(sub[close_col], errors="coerce")
        vol_s = pd.to_numeric(sub[vol_col], errors="coerce").fillna(0.0) if vol_col else pd.Series(0.0, index=sub.index)
        close_s.index = sub[date_col]
        vol_s.index = sub[date_col]
        close_s = close_s.dropna()
        if len(close_s) >= 25:
          return close_s, vol_s.reindex(close_s.index).fillna(0.0)
  except Exception:
    pass

  return pd.Series(dtype=float), pd.Series(dtype=float)


def fetch_prices_with_fallback(
    tickers: list[str],
) -> tuple[dict[str, tuple[pd.Series, pd.Series, bool, str]], dict[str, int]]:
  results: dict[str, tuple[pd.Series, pd.Series, bool, str]] = {}
  yf_ok = 0
  ak_ok = 0
  errors_preview: list[str] = []

  candidates = list(dict.fromkeys(tickers + [to_hk_4digit_ticker(t) for t in tickers]))
  bulk_df = pd.DataFrame()
  try:
    bulk_df = yf.download(
        candidates,
        period="1y",
        interval="1d",
        auto_adjust=False,
        progress=False,
        threads=False,
    )
  except Exception as e:
    errors_preview.append(f"yf_bulk:{type(e).__name__}")

  for t in tickers:
    c, v = extract_close_and_volume(bulk_df, t)
    if len(c) >= 25:
      results[t] = (c, v, True, "yfinance")
      yf_ok += 1
    else:
      results[t] = (pd.Series(dtype=float), pd.Series(dtype=float), False, "none")

  for t in [k for k, (_, _, ok, _) in results.items() if not ok]:
    for sym in (t, to_hk_4digit_ticker(t)):
      try:
        hist = yf.Ticker(sym).history(period="1y", interval="1d", auto_adjust=False)
        c, v = extract_close_and_volume(hist, sym)
        if len(c) >= 25:
          results[t] = (c, v, True, "yfinance")
          yf_ok += 1
          break
      except Exception as e:
        if len(errors_preview) < 5:
          errors_preview.append(f"yf_{sym}:{type(e).__name__}")
      time.sleep(0.15)

  for t in [k for k, (_, _, ok, _) in results.items() if not ok]:
    c, v = _fetch_akshare_hk_daily(t)
    if len(c) >= 25:
      results[t] = (c, v, True, "akshare")
      ak_ok += 1
    else:
      results[t] = (pd.Series(dtype=float), pd.Series(dtype=float), False, "none")
    time.sleep(0.2)

  if errors_preview:
    print("price_fetch_errors_sample:", ", ".join(errors_preview))

  return results, {"yf_ok": yf_ok, "ak_ok": ak_ok}


def calc_stage2_breakout(close_s: pd.Series, vol_s: pd.Series, is_real_bars: bool) -> dict:
  if not is_real_bars or len(close_s) < 60:
    return {
        "stage_status": "NA",
        "stage2_breakout": False,
        "stage2_pre_breakout": False,
        "vol_ratio": None,
    }

  c_now = float(close_s.iloc[-1])
  w150 = min(150, len(close_s))
  ma150_s = close_s.rolling(w150).mean()
  ma150_now = float(ma150_s.iloc[-1])
  ma150_prev_idx = -min(11, len(ma150_s.dropna()))
  ma150_prev = float(ma150_s.dropna().iloc[ma150_prev_idx]) if len(ma150_s.dropna()) >= 2 else ma150_now

  ma150_rising = ma150_now >= ma150_prev
  high20_prev = float(close_s.iloc[-21:-1].max()) if len(close_s) >= 21 else float(close_s.iloc[:-1].max())
  is_new_high20 = c_now >= high20_prev * 0.995
  near_high20 = c_now >= high20_prev * 0.97

  vol_ma20 = float(vol_s.rolling(min(20, len(vol_s))).mean().iloc[-1])
  vol_ratio = float(vol_s.iloc[-1] / vol_ma20) if vol_ma20 > 0 else 0.0

  if c_now > ma150_now and ma150_rising:
    if is_new_high20 and vol_ratio >= 1.4:
      status = "S2_BO"
      is_bo = True
      is_pre = False
    elif vol_ratio >= 1.1 or near_high20:
      status = "S2_PRE"
      is_bo = False
      is_pre = True
    else:
      status = "S2"
      is_bo = False
      is_pre = False
  elif abs(c_now - ma150_now) / ma150_now <= 0.05:
    status = "S1"
    is_bo = False
    is_pre = False
  else:
    status = "S3/4"
    is_bo = False
    is_pre = False

  return {
      "stage_status": status,
      "stage2_breakout": is_bo,
      "stage2_pre_breakout": is_pre,
      "vol_ratio": _safe_num(vol_ratio, 2),
  }


def calc_metrics_adaptive(close_s: pd.Series, sector: str, is_real_bars: bool, rf_annual: float = 0.035) -> dict:
  s = pd.to_numeric(close_s, errors="coerce").dropna()
  n = len(s)
  if not is_real_bars or n < 25:
    return {
        "sharpe_60d": None,
        "sortino_60d": None,
        "calmar_120d": None,
        "bars_count": n if is_real_bars else 0,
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


def check_anti_dist(close_s: pd.Series, vol_s: pd.Series, flow_5d, flow_20d, sector: str, is_real_bars: bool) -> dict:
  f5_val = _parse_num(flow_5d)
  f20_val = _parse_num(flow_20d)
  has_f5, has_f20 = f5_val is not None, f20_val is not None
  if has_f5 and has_f20:
    flow_status, base_mult, min_vol = "OK", 1.00, 1.4
  elif has_f5 or has_f20:
    flow_status, base_mult, min_vol = "PARTIAL", 0.92, 1.5
  else:
    flow_status, base_mult, min_vol = "NA", 0.85, 1.6

  flow_fail = False
  if flow_status == "OK":
    if not (f5_val > 0 and f20_val > 0):
      flow_fail = True
  elif flow_status == "PARTIAL":
    avail = f5_val if has_f5 else f20_val
    if avail <= 0:
      flow_fail = True

  mult = 0.70 if flow_fail else base_mult
  if not is_real_bars or len(close_s) < 25 or len(vol_s) < 10:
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
  price_map, price_stats = fetch_prices_with_fallback(tickers)

  records = []
  for item in watchlist:
    t = item["ticker"]
    sector = item["sector"]
    fl = flow_map.get(t, {})
    flow_5d = fl.get("flow_5d") if fl.get("flow_5d") is not None else item.get("flow_5d")
    flow_20d = fl.get("flow_20d") if fl.get("flow_20d") is not None else item.get("flow_20d")

    close_s, vol_s, is_real_bars, price_src = price_map.get(
        t, (pd.Series(dtype=float), pd.Series(dtype=float), False, "none")
    )
    metrics = calc_metrics_adaptive(close_s, sector, is_real_bars)
    anti = check_anti_dist(close_s, vol_s, flow_5d, flow_20d, sector, is_real_bars)
    s2 = calc_stage2_breakout(close_s, vol_s, is_real_bars)

    records.append({
        "ticker": t,
        "name": item["name"],
        "sector": sector,
        "sources": item.get("sources", []),
        "source_label": "+".join(item.get("sources", [])),
        "price_source": price_src,
        "flow_5d": _safe_num(flow_5d, 2),
        "flow_20d": _safe_num(flow_20d, 2),
        **metrics,
        **anti,
        **s2,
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
  flow_partial_count = sum(1 for x in rows if x.get("flow_status") == "PARTIAL")
  s2_bo_count = sum(1 for x in rows if x.get("stage2_breakout") is True)
  s2_pre_count = sum(1 for x in rows if x.get("stage2_pre_breakout") is True)
  print(
      f"universe={len(rows)} yf_ok={price_stats['yf_ok']} ak_ok={price_stats['ak_ok']} "
      f"bars_ok={bars_ok_count} flow_ok={flow_matched_count} flow_partial={flow_partial_count} "
      f"s2_bo={s2_bo_count} s2_pre={s2_pre_count}"
  )

  out_path = Path("data/latest.json")
  out_path.parent.mkdir(parents=True, exist_ok=True)
  payload = {
      "updated_at": datetime.now(timezone.utc).isoformat(),
      "universe_count": len(rows),
      "yf_ok_count": price_stats["yf_ok"],
      "ak_ok_count": price_stats["ak_ok"],
      "bars_ok_count": bars_ok_count,
      "flow_matched_count": flow_matched_count,
      "flow_partial_count": flow_partial_count,
      "s2_bo_count": s2_bo_count,
      "s2_pre_count": s2_pre_count,
      "rows": rows,
  }
  clean_payload = _sanitize_json(payload)
  out_path.write_text(
      json.dumps(clean_payload, ensure_ascii=False, indent=2, allow_nan=False),
      encoding="utf-8",
  )


if __name__ == "__main__":
  main()
