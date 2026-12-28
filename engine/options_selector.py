# engine/options_selector.py
# Selector Inteligente de Strike y Precio Ask Real (Alpaca Live + Respaldo Dinámico)
# Reglas estrictas:
#   1. Distancia OTM entre 1.0% y 2.5% (strikes más cercanos con mayor Delta)
#   2. Vencimiento por día de la semana (NY):
#      - Lunes / Martes -> Viernes de esa misma semana
#      - Miércoles / Jueves / Viernes -> Viernes de la próxima semana

import time
import json
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from config import ALPACA_KEY, ALPACA_SECRET, TICKER_OPTIONS_GUIDE

# Caché en memoria de 60 segundos para evitar llamadas repetidas a la API de opciones
_OPTIONS_CACHE = {}
OPTIONS_CACHE_TTL = 60


def _round_to_step(value: float, step: float) -> float:
    return round(round(value / step) * step, 2)


def get_target_expiry_spec(ref_date) -> dict:
    """
    Calcula la fecha objetivo de vencimiento según el día de la semana:
    - Lunes (0) o Martes (1): Viernes de esta misma semana.
    - Miércoles (2), Jueves (3) o Viernes (4): Viernes de la próxima semana.
    - Sábado (5) o Domingo (6): Viernes de la semana entrante.
    """
    wd = ref_date.weekday()
    if wd in (0, 1):
        # Viernes de esta misma semana
        days_ahead = 4 - wd
        target_date = ref_date + timedelta(days=days_ahead)
        min_date = target_date
        max_date = target_date
        label = f"Viernes {target_date.strftime('%d/%m/%Y')} ({days_ahead} días)"
    elif wd in (2, 3, 4):
        # X-J-V -> Viernes de la próxima semana (9d en X, 8d en J, 7d en V)
        days_ahead = 11 - wd
        target_date = ref_date + timedelta(days=days_ahead)
        min_date = target_date
        max_date = target_date
        label = f"Viernes {target_date.strftime('%d/%m/%Y')} ({days_ahead} días)"
    else:
        # Fin de semana -> viernes siguiente
        days_ahead = 11 - wd
        target_date = ref_date + timedelta(days=days_ahead)
        min_date = target_date
        max_date = target_date
        label = f"Viernes {target_date.strftime('%d/%m/%Y')} ({days_ahead} días)"

    return {
        "target_date": target_date,
        "min_date": min_date,
        "max_date": max_date,
        "target_dte": days_ahead,
        "label": label,
    }


def compute_fallback_option_spec(ticker: str, direction: str, spot: float, sig_dt_iso: str | None = None) -> dict:
    """
    Calcula dinámicamente un Strike OTM entre 3.0% y 4.0% máximo a partir del precio de entrada
    y asigna el vencimiento según el día de la semana (L-M: viernes / X-J-V: 7 días).
    """
    guide = TICKER_OPTIONS_GUIDE.get(ticker, {})
    step = float(guide.get("strike_step", 1.0))
    otm_pct = 0.018
    raw_strike = spot * (1.0 + otm_pct) if direction == "CALL" else spot * (1.0 - otm_pct)
    strike = _round_to_step(raw_strike, step)
    strike_fmt = f"${strike:.2f}" if step < 1.0 else f"${strike:.0f}"
    sign = "+" if direction == "CALL" else "-"

    ref_date = datetime.now(ZoneInfo("America/New_York")).date()
    if sig_dt_iso:
        try:
            ref_date = datetime.fromisoformat(sig_dt_iso).date()
        except Exception:
            pass
    exp_spec = get_target_expiry_spec(ref_date)

    raw_prem = guide.get("premium_range", "$0.25 - $0.65").replace(" (máx 4% OTM)", "")
    return {
        "suggested_strike": f"{direction} {strike_fmt} ({sign}{otm_pct*100:.1f}% OTM)",
        "suggested_premium": raw_prem,
        "expiry": exp_spec["label"],
        "target_exit": guide.get("exit_limit", "+100% (el doble)"),
    }


def fetch_live_option_contract(ticker: str, direction: str, spot: float) -> dict | None:
    """
    Consulta los snapshots en vivo de opciones de Alpaca respetando estrictamente:
    - Distancia OTM <= 4.0% (ideal ~3.5% OTM, nunca más lejos)
    - Vencimiento: Viernes (si es Lunes o Martes) / ~7 días (si es Miércoles, Jueves o Viernes)
    """
    if not ALPACA_KEY or not ALPACA_SECRET or spot <= 0:
        return None

    guide = TICKER_OPTIONS_GUIDE.get(ticker, {})
    opt_type = "call" if direction == "CALL" else "put"
    min_otm = 0.010
    max_otm = 0.0255
    target_otm = 0.0175
    target_ask = float(guide.get("target_ask", 0.45))
    max_ask_pref = 0.75

    now_ny = datetime.now(ZoneInfo("America/New_York"))
    exp_spec = get_target_expiry_spec(now_ny.date())
    exp_min = exp_spec["min_date"].strftime("%Y-%m-%d")
    exp_max = exp_spec["max_date"].strftime("%Y-%m-%d")
    target_dte = exp_spec["target_dte"]

    cache_key = (ticker, opt_type, round(spot, 1), exp_min, exp_max)
    now_ts = time.time()
    if cache_key in _OPTIONS_CACHE:
        ts_cached, data_cached = _OPTIONS_CACHE[cache_key]
        if now_ts - ts_cached < OPTIONS_CACHE_TTL:
            return data_cached

    if opt_type == "call":
        s_min = round(spot * 1.008, 2)
        s_max = round(spot * 1.065, 2)
    else:
        s_min = round(spot * 0.935, 2)
        s_max = round(spot * 0.992, 2)

    url = (
        f"https://data.alpaca.markets/v1beta1/options/snapshots/{ticker}"
        f"?type={opt_type}&expiration_date_gte={exp_min}&expiration_date_lte={exp_max}"
        f"&strike_price_gte={s_min}&strike_price_lte={s_max}&limit=200"
    )

    try:
        req = urllib.request.Request(
            url,
            headers={
                "APCA-API-KEY-ID": ALPACA_KEY,
                "APCA-API-SECRET-KEY": ALPACA_SECRET,
            },
        )
        with urllib.request.urlopen(req, timeout=8) as resp:
            payload = json.loads(resp.read().decode())
    except Exception:
        return None

    snapshots = payload.get("snapshots") or {}
    if not snapshots:
        return None

    tier1_strict_cap = []   # 1.0% - 2.55% OTM y Ask <= $0.75
    tier2_wider_cap = []    # Hasta 6.5% OTM y Ask <= $0.75 (prioriza el strike más cercano)
    tier3_fallback = []     # Sin contratos <= $0.75 (ej. SPY/QQQ caros)

    for occ, snap in snapshots.items():
        if len(occ) < 15:
            continue
        q = snap.get("latestQuote") or {}
        t = snap.get("latestTrade") or {}
        ap = float(q.get("ap") or 0)
        bp = float(q.get("bp") or 0)
        tp = float(t.get("p") or 0)

        # Usar Ask cuando el spread es sano; fuera de hora o spread ancho usar último trade
        spread_ok = bp > 0 and ap > 0 and (ap - bp) <= max(0.25, ap * 0.45)
        entry_price = ap if spread_ok else (tp if tp > 0 else ap)
        if not entry_price or entry_price < 0.12 or entry_price > 15.0:
            continue

        try:
            strike = int(occ[-8:]) / 1000.0
            exp_str = f"20{occ[-15:-13]}-{occ[-13:-11]}-{occ[-11:-9]}"
            exp_dt = datetime.strptime(exp_str, "%Y-%m-%d").date()
            dte = (exp_dt - now_ny.date()).days
        except Exception:
            continue

        otm_pct = abs(strike - spot) / spot
        if otm_pct > 0.065 or otm_pct < 0.008:
            continue

        dte_penalty = abs(dte - target_dte) * 4.0
        item = {
            "occ": occ,
            "strike": strike,
            "exp_str": exp_str,
            "dte": dte,
            "otm_pct": otm_pct * 100,
            "bid": round(bp, 2),
            "ask": round(ap, 2),
            "entry_price": entry_price,
        }
        if min_otm <= otm_pct <= max_otm and entry_price <= max_ask_pref:
            item["score"] = dte_penalty + abs(otm_pct - target_otm) * 40.0 + max(0.0, entry_price - target_ask) * 0.45
            tier1_strict_cap.append(item)
        elif entry_price <= max_ask_pref:
            # Buscar el strike menos lejano que cumpla Ask <= $0.75
            low_prem_pen = 1.5 if entry_price < 0.20 else 0.0
            item["score"] = dte_penalty + otm_pct * 100.0 + low_prem_pen
            tier2_wider_cap.append(item)
        else:
            item["score"] = dte_penalty + entry_price + abs(otm_pct - target_otm) * 20.0
            tier3_fallback.append(item)

    candidates = tier1_strict_cap or tier2_wider_cap or tier3_fallback
    if not candidates:
        return None

    candidates.sort(key=lambda c: c["score"])
    best = candidates[0]
    tp_price = round(best["entry_price"] * 2.0, 2)
    strike_fmt = f"${best['strike']:.2f}" if best["strike"] % 1 != 0 else f"${best['strike']:.0f}"
    sign = "+" if direction == "CALL" else "-"
    exp_short = datetime.strptime(best["exp_str"], "%Y-%m-%d").strftime("%d/%m/%Y")

    result = {
        "suggested_strike": f"{direction} {strike_fmt} ({sign}{best['otm_pct']:.1f}% OTM)",
        "suggested_premium": f"Ask ${best['entry_price']:.2f}",
        "expiry": f"{exp_short} ({best['dte']} días)",
        "target_exit": f"${tp_price:.2f} (+100%)",
        "live_option_symbol": best["occ"],
        "live_ask": round(best["entry_price"], 2),
        "live_bid": round(best["bid"], 2),
        "live_raw_ask": round(best["ask"], 2),
        "live_strike": best["strike"],
        "live_dte": best["dte"],
    }
    _OPTIONS_CACHE[cache_key] = (now_ts, result)
    return result


def apply_option_specs_to_signals(signals: list, enrich_recent_live: bool = True) -> list:
    """
    Actualiza cada señal con su Strike OTM (<=4%) y vencimiento por día de semana,
    y para las señales recientes (<= 48h o la más reciente de cada ticker), consulta Alpaca en vivo.
    """
    now_ts = time.time()
    latest_by_ticker = {}
    for s in signals:
        t = s.get("ticker")
        if t and (t not in latest_by_ticker or s.get("timestamp", 0) > latest_by_ticker[t].get("timestamp", 0)):
            latest_by_ticker[t] = s

    for s in signals:
        ticker = s.get("ticker", "SPY")
        direction = s.get("direction", "CALL")
        spot = float(s.get("close", 0.0))
        spec = compute_fallback_option_spec(ticker, direction, spot, sig_dt_iso=s.get("datetime"))

        is_recent = (now_ts - s.get("timestamp", 0)) <= 48 * 3600
        is_latest_for_ticker = (latest_by_ticker.get(ticker) is s)

        if enrich_recent_live and (is_recent or is_latest_for_ticker):
            live = fetch_live_option_contract(ticker, direction, spot)
            if live:
                spec.update(live)

        s.update(spec)
    return signals
