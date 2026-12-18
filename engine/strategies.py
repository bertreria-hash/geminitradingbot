# engine/strategies.py
# GEMINITRADINGBOT - Suite Élite 1H (PM20, PM40, PM100, PM200 y RSI14)
# Reglas depuradas de alta fiabilidad (>= 11:00 NY cierre, sin velas de apertura caóticas):
#   - G1 · Techo PM100 (PUT): Rebote contra PM100 descendente con rechazo rojo limpio
#   - G2 · RSI Techo 100 (PUT): Sobrecompra RSI >= 58 bajo tendencia bajista (PM20 < PM40 y PM100 < PM200)
#   - G4 · Canal Libre (CALL): Ruptura de canal bajista >= 15 velas sin techo PM100/PM200 cercano y PM20 al alza
#   - G5 · MM40 Libre (CALL): '20 sobre 40' con MM40 subiendo y sin techo PM100/PM200 cercano

import pandas as pd
from config import (
    TICKER_OPTIONS_GUIDE,
    MIN_HOUR_NY,
    MAX_DISTANCE_FROM_MM40,
    MIN_SOLID_BODY_RATIO,
    RSI_OVERBOUGHT_PUT,
    RSI_MIN_PUT,
    GAP_TRAP_MIN_PCT,
)


def _is_solid_red(bar) -> bool:
    rng = float(bar["high"] - bar["low"])
    body = float(bar["open"] - bar["close"])
    if rng <= 0 or body <= 0 or (body / rng) < MIN_SOLID_BODY_RATIO:
        return False
    lower_wick = float(bar["close"] - bar["low"])
    return lower_wick <= body * 0.65


def _is_solid_green(bar) -> bool:
    rng = float(bar["high"] - bar["low"])
    body = float(bar["close"] - bar["open"])
    if rng <= 0 or body <= 0 or (body / rng) < MIN_SOLID_BODY_RATIO:
        return False
    upper_wick = float(bar["high"] - bar["close"])
    return upper_wick <= body * 0.65


def _build_signal(rule: str, direction: str, ticker: str, bar, extra: dict | None = None) -> dict:
    guide = TICKER_OPTIONS_GUIDE.get(ticker, {})
    bar_dt = bar["datetime"]
    close_hour = bar_dt.hour + 1
    candle_period_str = f"{bar_dt.strftime('%H:%M')} a {close_hour:02d}:00 NY"
    signal_time_str = f"{close_hour:02d}:00 NY (cierre de vela)"

    sig = {
        "rule": rule,
        "direction": direction,
        "ticker": ticker,
        "datetime": bar_dt.isoformat(),
        "timestamp": int(bar["timestamp_sec"]),
        "close": float(bar["close"]),
        "mm100": float(round(bar["mm100"], 2)) if pd.notna(bar["mm100"]) else None,
        "mm200": float(round(bar["mm200"], 2)) if pd.notna(bar["mm200"]) else None,
        "rsi14": float(round(bar["rsi14"], 1)) if pd.notna(bar["rsi14"]) else None,
        "candle_period": candle_period_str,
        "signal_time": signal_time_str,
        "target_exit": guide.get("exit_limit", "+100% (el doble)"),
        "suggested_strike": guide.get("strike_type", "OTM"),
        "suggested_premium": guide.get("premium_range", "N/A"),
        "expiry": guide.get("expiry", "L-M: Viernes / X-J-V: máx. 7 días"),
    }
    if extra:
        sig.update(extra)
    return sig


def strat_g1_techo_pm100(df: pd.DataFrame, idx: int, ticker: str = "DKNG"):
    """
    G1 · Techo PM100 (PUT):
    - Horario >= 11:00 NY cierre (bar.hour >= 10).
    - Macro bajista: PM100 < PM200 y PM100 descendente.
    - RSI(14) >= 42 (evita vender cuando ya está sobrevendido).
    - El precio venía por debajo (< PM100 * 0.995), toca/roza PM100 y cierra rojo sólido debajo rompiendo prev.low.
    """
    if idx < 205:
        return None
    bar = df.iloc[idx]
    prev = df.iloc[idx - 1]
    if bar["datetime"].hour < MIN_HOUR_NY or pd.isna(bar["mm200"]) or pd.isna(bar["rsi14"]):
        return None

    m100 = float(bar["mm100"])
    m200 = float(bar["mm200"])
    c = float(bar["close"])
    if not (m100 < m200 and m100 <= float(df["mm100"].iloc[idx - 5]) and float(bar["rsi14"]) >= RSI_MIN_PUT):
        return None

    recent_high = float(df["high"].iloc[idx - 4 : idx + 1].max())
    prior_min = float(df["close"].iloc[idx - 5 : idx].min())
    if recent_high >= m100 * 0.994 and prior_min < m100 * 0.995 and c < m100 and _is_solid_red(bar) and c < float(prev["low"]):
        return _build_signal("G1 · Techo PM100", "PUT", ticker, bar, extra={"techo_pm100": round(m100, 2)})
    return None


def strat_g2_rsi_techo(df: pd.DataFrame, idx: int, ticker: str = "DKNG"):
    """
    G2 · RSI Techo 100 (PUT):
    - Horario >= 11:00 NY cierre.
    - Macro bajista: PM100 < PM200, pendiente PM100 <= 0 y precio < PM200.
    - Rebote de alivio con RSI(14) >= 58 en últimas 3 velas.
    - Cierra vela roja sólida rompiendo prev.low.
    """
    if idx < 205:
        return None
    bar = df.iloc[idx]
    prev = df.iloc[idx - 1]
    if bar["datetime"].hour < MIN_HOUR_NY or pd.isna(bar["mm200"]) or pd.isna(bar["rsi14"]):
        return None

    m20 = float(bar["mm20"])
    m40 = float(bar["mm40"])
    m100 = float(bar["mm100"])
    m200 = float(bar["mm200"])
    c = float(bar["close"])
    if not (m20 < m40 and m100 < m200 and m100 <= float(df["mm100"].iloc[idx - 5]) and c < m200):
        return None

    max_rsi = float(df["rsi14"].iloc[idx - 3 : idx + 1].max())
    if max_rsi >= RSI_OVERBOUGHT_PUT and _is_solid_red(bar) and c < float(prev["low"]):
        return _build_signal("G2 · RSI Techo 100", "PUT", ticker, bar, extra={"peak_rsi": round(max_rsi, 1)})
    return None


def strat_g3_gap_trampa(df: pd.DataFrame, idx: int, ticker: str = "DKNG"):
    """
    G3 · Gap Trampa (PUT):
    - Confirmada en la 2.ª vela del día (10:00–11:00 NY) para evitar ruido de apertura.
    - Tendencia bajista: PM40 < PM100, precio < PM100 y RSI(14) >= 42.
    - Gap alcista de apertura >= +0.30% que falla cerrando vela roja sólida bajo open y bajo mínimo de apertura.
    """
    if idx < 205:
        return None
    bar = df.iloc[idx]
    if bar["datetime"].hour < MIN_HOUR_NY or pd.isna(bar["mm100"]) or pd.isna(bar["rsi14"]):
        return None

    c = float(bar["close"])
    m40 = float(bar["mm40"])
    m100 = float(bar["mm100"])
    if not (m40 < m100 and c < m100 and float(bar["rsi14"]) >= RSI_MIN_PUT and _is_solid_red(bar)):
        return None

    cur_date = bar["datetime"].date()
    day_bars = df[(df["datetime"].dt.date == cur_date) & (df.index <= idx)]
    if len(day_bars) != 2:
        return None

    first_bar = day_bars.iloc[0]
    prev_day_bars = df[df["datetime"].dt.date < cur_date]
    if len(prev_day_bars) == 0:
        return None

    prev_close = float(prev_day_bars.iloc[-1]["close"])
    gap_pct = (float(first_bar["open"]) - prev_close) / prev_close
    if gap_pct >= GAP_TRAP_MIN_PCT and c < float(first_bar["open"]) and c < float(first_bar["low"]):
        return _build_signal(
            "G3 · Gap Trampa",
            "PUT",
            ticker,
            bar,
            extra={"gap_pct": round(gap_pct * 100.0, 2), "day_open": round(float(first_bar["open"]), 2)},
        )
    return None


def strat_g4_canal_libre_call(df: pd.DataFrame, idx: int, ticker: str = "DKNG"):
    """
    G4 · Canal Libre (CALL):
    - Ruptura limpia de canal bajista (>= 15 velas, 2 máximos decrecientes) tras 11:00 NY cierre.
    - MM20 con pendiente positiva (> hace 3 velas) y sin sobre-extensión sobre MM40 (<= 2.5%).
    - Filtro anti-muro institucional: SIN techo cercano de PM100 ni PM200 (< 2.5% arriba).
    """
    if idx < 205:
        return None
    bar = df.iloc[idx]
    if bar["datetime"].hour < MIN_HOUR_NY or pd.isna(bar["mm200"]) or pd.isna(bar["mm40"]):
        return None
    if not _is_solid_green(bar):
        return None

    c = float(bar["close"])
    m20 = float(bar["mm20"])
    m40 = float(bar["mm40"])
    m100 = float(bar["mm100"])
    m200 = float(bar["mm200"])

    # Filtro anti-zona cara y pendiente MM20 positiva
    if (c - m40) / m40 > MAX_DISTANCE_FROM_MM40:
        return None
    if m20 <= float(df["mm20"].iloc[idx - 3]):
        return None

    # Sin techo cercano PM100 / PM200 (< 2.5% arriba)
    if (0 < (m100 - c) / c <= 0.025) or (0 < (m200 - c) / c <= 0.025):
        return None

    # Confirmación intradía y resistencia MM40 descendente
    day_bars = df[df["datetime"].dt.date == bar["datetime"].date()]
    prior_bars = day_bars[day_bars["datetime"] < bar["datetime"]]
    if len(prior_bars) > 0 and float(bar["high"]) < float(prior_bars["high"].max()) * 0.9995:
        return None

    if c <= m40:
        mm40_slope = (m40 - float(df["mm40"].iloc[idx - 4])) / float(df["mm40"].iloc[idx - 4])
        if mm40_slope < -0.001 and float(bar["high"]) >= m40 * 0.998:
            return None

    lookback = 35
    start = max(0, idx - lookback)
    window = df.iloc[start : idx - 1]
    if len(window) < 15 or sum(window["mm40"] > window["mm20"]) < len(window) * 0.38:
        return None

    highs = []
    for j in range(start + 2, idx - 2):
        if float(df["high"].iloc[j]) == float(df["high"].iloc[j - 2 : j + 3].max()):
            highs.append((j, float(df["high"].iloc[j])))
    if len(highs) < 2:
        return None

    for a in range(len(highs) - 1):
        p1_idx, p1_high = highs[a]
        for b in range(a + 1, len(highs)):
            p2_idx, p2_high = highs[b]
            if p2_idx - p1_idx < 8 or idx - p1_idx < 15 or p2_high >= p1_high:
                continue

            slope = (p2_high - p1_high) / (p2_idx - p1_idx)
            valid_ceiling = True
            for k in range(p1_idx, idx):
                line_val = p1_high + slope * (k - p1_idx)
                if float(df["close"].iloc[k]) > line_val * 1.0015:
                    valid_ceiling = False
                    break
            if not valid_ceiling:
                continue

            line_now = p1_high + slope * (idx - p1_idx)
            line_prev = p1_high + slope * (idx - 1 - p1_idx)
            if c > line_now * 1.001 and float(df["close"].iloc[idx - 1]) <= line_prev:
                return _build_signal(
                    "G4 · Canal Libre",
                    "CALL",
                    ticker,
                    bar,
                    extra={
                        "line_break": float(round(line_now, 2)),
                        "peak_high": float(round(p1_high, 2)),
                        "channel_bars": idx - p1_idx,
                    },
                )
    return None


def strat_g5_mm40_libre_call(df: pd.DataFrame, idx: int, ticker: str = "DKNG"):
    """
    G5 · MM40 Libre (CALL):
    - Contexto alcista macro real: MM20 > MM40, MM40 subiendo (> hace 4 velas),
      precio por encima de PM100 y PM200, y PM100 con pendiente positiva (> hace 8 velas).
    - RSI(14) <= 62 (evita comprar en techos recalentados).
    - Horario >= 11:00 NY cierre y vela verde sólida limpia.
    - Sin techo cercano PM100/PM200 (< 2.5% arriba) ni sobre-extensión (> 2.5% sobre MM40).
    - Retroceso previo tocando o rozando la MM40 ([-1.2%, +0.7%]) y ruptura de línea descendente.
    """
    if idx < 205:
        return None
    bar = df.iloc[idx]
    if bar["datetime"].hour < MIN_HOUR_NY or pd.isna(bar["mm200"]) or pd.isna(bar["mm40"]) or pd.isna(bar["rsi14"]):
        return None
    if not _is_solid_green(bar):
        return None

    c = float(bar["close"])
    m20 = float(bar["mm20"])
    m40 = float(bar["mm40"])
    m100 = float(bar["mm100"])
    m200 = float(bar["mm200"])

    if not (m20 > m40 and m40 > float(df["mm40"].iloc[idx - 4])):
        return None
    if not (c > m100 and c > m200 and m100 > float(df["mm100"].iloc[idx - 8])):
        return None
    if float(bar["rsi14"]) > 62.0:
        return None
    if (c - m40) / m40 > MAX_DISTANCE_FROM_MM40:
        return None
    if (0 < (m100 - c) / c <= 0.025) or (0 < (m200 - c) / c <= 0.025):
        return None

    start_idx = max(40, idx - 14)
    sub = df.iloc[start_idx : idx - 1]
    if len(sub) < 2:
        return None

    peak_rel = int(sub["high"].values.argmax())
    peak_idx = start_idx + peak_rel
    if idx - peak_idx < 2:
        return None
    peak_price = float(df["high"].iloc[peak_idx])

    touched_mm40 = False
    for k in range(peak_idx, idx):
        mm40_k = float(df["mm40"].iloc[k])
        diff = (float(df["low"].iloc[k]) - mm40_k) / mm40_k
        if -0.012 <= diff <= 0.007:
            touched_mm40 = True
            break
    if not touched_mm40:
        return None

    best_slope = None
    for p2 in range(peak_idx + 1, idx):
        slope = (float(df["high"].iloc[p2]) - peak_price) / (p2 - peak_idx)
        if slope >= 0:
            continue
        if all(float(df["close"].iloc[k]) <= (peak_price + slope * (k - peak_idx)) * 1.001 for k in range(peak_idx + 1, idx)):
            if best_slope is None or slope > best_slope:
                best_slope = slope

    if best_slope is None:
        return None

    line_now = peak_price + best_slope * (idx - peak_idx)
    line_prev = peak_price + best_slope * (idx - 1 - peak_idx)
    if c > line_now and float(df["close"].iloc[idx - 1]) <= line_prev:
        return _build_signal(
            "G5 · MM40 Libre",
            "CALL",
            ticker,
            bar,
            extra={"line_break": float(round(line_now, 2)), "peak_high": float(round(peak_price, 2))},
        )
    return None


def strat_g3_rebote_macd_vwap_call(df: pd.DataFrame, idx: int, ticker: str = "DKNG"):
    """
    Estrategia G3 (CALL): Rebote temprano MACD < 0 + > VWAP
    ---------------------------------------------------------
    Caza giros alcistas tempranos sin esperar a que PM20 cruce PM40:
    1. Vela actual VERDE SÓLIDA (cuerpo >= 0.3% y mecha superior <= 60% del cuerpo).
    2. MACD (12,26,9) por debajo de 0 cruza al alza su línea Signal.
    3. Precio cierra por encima del VWAP diario (confirma demanda institucional).
    """
    if idx < 45:
        return None

    bar = df.iloc[idx]
    prev = df.iloc[idx - 1]
    if bar["datetime"].hour < 9:
        return None

    rng = float(bar["high"]) - float(bar["low"])
    if rng <= 0 or float(bar["close"]) <= float(bar["open"]):
        return None
    body = float(bar["close"]) - float(bar["open"])
    if body / float(bar["open"]) < 0.003 or (float(bar["high"]) - float(bar["close"])) > body * 0.6:
        return None

    if pd.isna(bar.get("macd")) or pd.isna(bar.get("macd_sig")) or pd.isna(bar.get("vwap")):
        return None

    if not (float(bar["macd"]) < 0 and float(bar["macd"]) > float(bar["macd_sig"]) and float(prev["macd"]) <= float(prev["macd_sig"])):
        return None

    if float(bar["close"]) <= float(bar["vwap"]):
        return None

    return _build_signal(
        "G3 · Rebote MACD+VWAP",
        "CALL",
        ticker,
        bar,
        extra={"vwap": float(round(bar["vwap"], 2))},
    )
