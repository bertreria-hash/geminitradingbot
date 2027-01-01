# panel/backend.py
# Backend en tiempo real para GEMINITRADINGBOT 1H (Suite Élite G1–G4)

import os
import sys
import time
import threading
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from config import TICKERS, DAYS_HISTORY, TICKER_OPTIONS_GUIDE, COOLDOWN_BARS, PUT_ONLY_TICKERS
from data.provider import get_hourly_bars
from engine.indicators import add_moving_averages
from engine.strategies import (
    strat_g1_techo_pm100,
    strat_g2_rsi_techo,
    strat_g3_rebote_macd_vwap_call,
    strat_g4_canal_libre_call,
    strat_g5_mm40_libre_call,
)
from engine.notifications import check_and_notify_new_signals, notify_signal
from engine.options_selector import apply_option_specs_to_signals

app = FastAPI(title="GEMINITRADINGBOT 1H · Suite Élite (G1–G4)")

STATE = {
    "signals": [],
    "last_update": None,
    "is_calculating": False,
    "lock": threading.Lock(),
}


def compute_signals_for_ticker(ticker: str, force_refresh: bool = False):
    df = get_hourly_bars(ticker, days=DAYS_HISTORY, force_refresh=force_refresh)
    df = add_moving_averages(df)

    signals = []
    last_put_idx = -COOLDOWN_BARS - 1
    last_call_idx = -COOLDOWN_BARS - 1

    for i in range(205, len(df)):
        if i - last_put_idx >= COOLDOWN_BARS:
            res_put = (
                strat_g1_techo_pm100(df, i, ticker=ticker)
                or strat_g2_rsi_techo(df, i, ticker=ticker)
            )
            if res_put:
                signals.append(res_put)
                last_put_idx = i

        if i - last_call_idx >= COOLDOWN_BARS:
            res_call = (
                strat_g4_canal_libre_call(df, i, ticker=ticker)
                or strat_g5_mm40_libre_call(df, i, ticker=ticker)
                or strat_g3_rebote_macd_vwap_call(df, i, ticker=ticker)
            )
            if res_call:
                signals.append(res_call)
                last_call_idx = i

    if ticker in PUT_ONLY_TICKERS:
        signals = [s for s in signals if s.get("direction") != "CALL"]

    signals.sort(key=lambda s: s["timestamp"])
    apply_option_specs_to_signals(signals, enrich_recent_live=True)
    return signals, df


def _attach_rule_win_rates(all_sigs: list, dfs_by_ticker: dict):
    """Calcula el % de acierto real por estrategia (+50% TP / -50% SL proxy en 3d) usando el histórico 1H."""
    ts_maps = {}
    for ticker, df in dfs_by_ticker.items():
        if df is None or df.empty or "timestamp_sec" not in df.columns:
            continue
        ts_list = df["timestamp_sec"].astype(int).tolist()
        ts_maps[ticker] = (
            {ts: i for i, ts in enumerate(ts_list)},
            df["high"].astype(float).tolist(),
            df["low"].astype(float).tolist(),
            df["close"].astype(float).tolist(),
        )
    rule_stats = {}
    for s in all_sigs:
        t = s.get("ticker")
        if t not in ts_maps:
            continue
        idx_map, highs, lows, closes = ts_maps[t]
        idx = idx_map.get(int(s.get("timestamp", 0)))
        if idx is None or idx + 2 >= len(closes):
            continue
        entry = closes[idx]
        if entry <= 0:
            continue
        end_i = min(len(closes) - 1, idx + 21)
        d_dir = s.get("direction", "CALL")
        res = None
        for j in range(idx + 1, end_i + 1):
            if d_dir == "PUT":
                if (entry - lows[j]) / entry >= 0.018:
                    res = True; break
                if (highs[j] - entry) / entry >= 0.018:
                    res = False; break
            else:
                if (highs[j] - entry) / entry >= 0.018:
                    res = True; break
                if (entry - lows[j]) / entry >= 0.018:
                    res = False; break
        if res is None:
            res = (entry - closes[end_i] > 0) if d_dir == "PUT" else (closes[end_i] - entry > 0)
        st = rule_stats.setdefault(s.get("rule", ""), [0, 0])
        st[1] += 1
        if res:
            st[0] += 1
    for s in all_sigs:
        st = rule_stats.get(s.get("rule", ""))
        if st and st[1] >= 3:
            s["est_win_rate"] = round(st[0] / st[1] * 100.0, 1)


def update_all_signals(force_refresh: bool = False):
    with STATE["lock"]:
        if STATE["is_calculating"]:
            return
        STATE["is_calculating"] = True

    try:
        all_sigs = []
        dfs_by_ticker = {}
        for ticker in TICKERS:
            try:
                sigs, df = compute_signals_for_ticker(ticker, force_refresh=force_refresh)
                all_sigs.extend(sigs)
                dfs_by_ticker[ticker] = df
            except Exception as e:
                print(f"[Gemini Backend Error] {ticker}: {e}")

        _attach_rule_win_rates(all_sigs, dfs_by_ticker)
        all_sigs.sort(key=lambda s: s["timestamp"], reverse=True)
        STATE["signals"] = all_sigs
        STATE["last_update"] = datetime.now(ZoneInfo("America/New_York")).isoformat()
        print(f"[Gemini Backend] {len(all_sigs)} señales totales (G1, G2, G4, G5) calculadas.")

        try:
            check_and_notify_new_signals(all_sigs)
        except Exception as e_notif:
            print(f"[Gemini Notificaciones Error] {e_notif}")
    finally:
        STATE["is_calculating"] = False


def _keepalive_peers():
    import urllib.request
    peers = [
        "https://grialtrading-q8q0.onrender.com/api/health",
        "https://papertrading-pro-0vym.onrender.com/api/health",
    ]
    for url in peers:
        try:
            urllib.request.urlopen(url, timeout=8).read()
        except Exception:
            pass


def _is_render_active_window(now_ny: datetime) -> bool:
    if now_ny.weekday() >= 5:
        return False
    hm = (now_ny.hour, now_ny.minute)
    return (8, 50) <= hm <= (16, 5)


def background_realtime_worker():
    update_all_signals(force_refresh=True)
    last_ping = 0.0
    while True:
        now_ny = datetime.now(ZoneInfo("America/New_York"))
        is_closing_window = (now_ny.hour == 15 and 54 <= now_ny.minute <= 58)
        time.sleep(5 if is_closing_window else 30)
        if _is_render_active_window(now_ny) and (time.time() - last_ping >= 240):
            last_ping = time.time()
            threading.Thread(target=_keepalive_peers, daemon=True).start()
        try:
            update_all_signals(force_refresh=True)
        except Exception as e:
            print(f"[Gemini Worker Error] {e}")


@app.on_event("startup")
def startup_event():
    t = threading.Thread(target=background_realtime_worker, daemon=True)
    t.start()


@app.head("/api/health")
@app.get("/api/health")
def health_check():
    return {"ok": True, "bot": "geminitradingbot"}


@app.get("/api/tickers")
def get_tickers():
    return {
        "tickers": TICKERS,
        "guide": TICKER_OPTIONS_GUIDE,
    }


@app.get("/api/bars/{ticker}")
def get_bars(ticker: str, refresh: bool = False):
    if ticker not in TICKERS:
        raise HTTPException(status_code=404, detail=f"Ticker {ticker} no configurado.")

    try:
        _, df = compute_signals_for_ticker(ticker, force_refresh=refresh)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    bars = []
    mm20_data, mm40_data, mm100_data, mm200_data = [], [], [], []

    for _, r in df.iterrows():
        ts = int(r["timestamp_sec"])
        bars.append({
            "time": ts,
            "open": float(r["open"]),
            "high": float(r["high"]),
            "low": float(r["low"]),
            "close": float(r["close"]),
        })
        if pd.notna(r["mm20"]):
            mm20_data.append({"time": ts, "value": float(r["mm20"])})
        if pd.notna(r["mm40"]):
            mm40_data.append({"time": ts, "value": float(r["mm40"])})
        if pd.notna(r["mm100"]):
            mm100_data.append({"time": ts, "value": float(r["mm100"])})
        if pd.notna(r["mm200"]):
            mm200_data.append({"time": ts, "value": float(r["mm200"])})

    ticker_signals = [s for s in STATE["signals"] if s["ticker"] == ticker]
    return {
        "ticker": ticker,
        "bars": bars,
        "mm20": mm20_data,
        "mm40": mm40_data,
        "mm100": mm100_data,
        "mm200": mm200_data,
        "signals": ticker_signals,
        "guide": TICKER_OPTIONS_GUIDE.get(ticker, {}),
    }


@app.get("/api/signals")
def get_signals(refresh: bool = False):
    if refresh:
        update_all_signals(force_refresh=True)
    return {
        "status": "calculando" if STATE["is_calculating"] else "ok",
        "last_update": STATE["last_update"],
        "count": len(STATE["signals"]),
        "signals": STATE["signals"],
    }


@app.post("/api/refresh")
@app.get("/api/refresh")
def force_refresh():
    update_all_signals(force_refresh=True)
    return {
        "status": "ok",
        "last_update": STATE["last_update"],
        "count": len(STATE["signals"]),
    }


@app.post("/api/test-alert")
@app.get("/api/test-alert")
def test_alert():
    test_sig = {
        "rule": "G1 · Techo PM100",
        "direction": "PUT",
        "ticker": "DKNG",
        "datetime": datetime.now(ZoneInfo("America/New_York")).isoformat(),
        "timestamp": int(datetime.now(ZoneInfo("America/New_York")).timestamp()),
        "close": 17.89,
        "mm100": 18.20,
        "mm200": 19.10,
        "rsi14": 54.2,
        "candle_period": "11:00 a 12:00 NY",
        "signal_time": "12:00 NY (cierre de vela)",
        "target_exit": "+100% (el doble)",
        "suggested_strike": "PUT $17.50 (-2.2% OTM)",
        "suggested_premium": "$0.20 - $0.75 (máx 4% OTM)",
        "expiry": "L-M: Viernes / X-J-V: máx. 7 días",
    }
    success = notify_signal(test_sig)
    return {
        "status": "ok" if success else "error",
        "detail": "Alerta GeminiTrading enviada correctamente" if success else "No se pudo enviar. Revisa config.py",
        "signal": test_sig,
    }


@app.head("/")
@app.get("/", response_class=HTMLResponse)
def index():
    html_path = os.path.join(os.path.dirname(__file__), "frontend", "index.html")
    with open(html_path, "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())


static_dir = os.path.join(os.path.dirname(__file__), "frontend")
app.mount("/static", StaticFiles(directory=static_dir), name="static")
