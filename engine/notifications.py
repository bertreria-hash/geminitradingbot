# engine/notifications.py
# Sistema de Notificaciones en Tiempo Real para Móvil (Telegram y Push)
# GEMINITRADINGBOT · Estrategias Cuantitativas 1H

import os
import json
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

from config import (
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
    NTFY_TOPIC,
    ENABLE_TELEGRAM_ALERTS,
    ENABLE_NTFY_ALERTS,
)

ALERTS_TRACKER_FILE = os.path.join(os.path.dirname(__file__), "..", "output", "sent_alerts.json")


def get_strategy_emoji_and_badge(rule: str, direction: str) -> tuple[str, str]:
    """Retorna el icono de triángulo/flecha y el nombre de la estrategia GeminiTrading."""
    r = rule.lower()
    if r.startswith("g1") or "techo pm100" in r:
        return "🥇🔻", "PUT G1·Techo PM100 (FLECHA DE ORO)"
    elif r.startswith("g2") or "rsi techo" in r:
        return "🥈🔽", "PUT G2·RSI Techo 100 (FLECHA DE PLATA)"
    elif r.startswith("g3") or "macd" in r:
        return "💎🔺", "CALL G3·Rebote MACD+VWAP"
    elif r.startswith("g4") or "canal" in r:
        return "🥇🔺", "CALL G4·Canal Libre (FLECHA DE ORO)"
    elif r.startswith("g5") or "mm40" in r:
        return "⬆️", "CALL G5·MM40 Libre"

    return ("🔺" if direction == "CALL" else "🔻"), f"{direction} · {rule}"


TOP_TICKERS = {"CMG", "APLD", "WULF", "SLV", "SOFI"}
HIGH_SPREAD_TICKERS = {"LYFT", "AA", "CMG", "CCL", "DKNG", "CLSK"}


def _build_spread_warning(s: dict, ticker: str) -> str:
    live_bid = float(s.get("live_bid") or 0)
    live_ask = float(s.get("live_raw_ask") or s.get("live_ask") or 0)
    has_quotes = live_bid > 0 and live_ask > 0 and live_ask >= live_bid
    spread_pct = ((live_ask - live_bid) / live_ask * 100.0) if has_quotes else 0.0
    is_high_spread = ticker.upper() in HIGH_SPREAD_TICKERS or (has_quotes and spread_pct >= 15.0)
    if not is_high_spread:
        return ""
    if has_quotes:
        rec_limit = round((live_bid + live_ask) / 2.0, 2)
        limit_line = (
            f"🛑 *LIMIT RECOMENDADO:* `${rec_limit:.2f}` "
            f"(Bid `${live_bid:.2f}` / Ask `${live_ask:.2f}` · Spread `{spread_pct:.1f}%`)\n"
        )
    else:
        limit_line = "🛑 *LIMIT RECOMENDADO:* Punto medio entre Bid y Ask *(NO entrar a Market)*\n"
    return (
        "🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥\n"
        "🚨🔴 *¡PELIGRO: SPREAD ALTO!* 🔴🚨\n"
        "⛔ *NO ENTRAR A MARKET — SOLO LIMIT*\n"
        f"{limit_line}"
        "🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥🟥\n"
    )


def format_signal_message(s: dict) -> str:
    """Formatea la alerta móvil para GEMINITRADINGBOT."""
    emoji, badge = get_strategy_emoji_and_badge(s.get("rule", ""), s.get("direction", "CALL"))
    ticker = s.get("ticker", "TICKER")
    direction = s.get("direction", "CALL")
    close = s.get("close", 0.0)
    signal_time = s.get("signal_time", "Cierre de vela")
    candle_period = s.get("candle_period", "")

    suggested_strike = s.get("suggested_strike", "OTM 1%-2.5%")
    suggested_premium = s.get("suggested_premium", "Ask <= $0.75")
    expiry = s.get("expiry", "Viernes")
    target_exit = s.get("target_exit", "+100% (el doble)")

    is_top = ticker.upper() in TOP_TICKERS
    top_banner = "⭐🔥 *¡¡TICKER TOP ALTA PROBABILIDAD!!* 🔥⭐\n" if is_top else ""
    spread_banner = _build_spread_warning(s, ticker)
    ticker_line = f"{emoji} *¡¡¡ {ticker} · {direction} !!!* 🏆" if is_top else f"{emoji} *{ticker} · {direction}*"

    msg = (
        f"{spread_banner}"
        f"{top_banner}"
        f"💎 *GEMINITRADINGBOT*\n"
        f"{ticker_line}\n"
        f"🏷️ *Estrategia:* {badge}\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"• *Strike sugerido:* `{suggested_strike}`\n"
        f"• *Prima:* `{suggested_premium}`\n"
        f"• *Vencimiento:* `{expiry}`\n"
        f"• *Salida programada:* *{target_exit}*"
    )
    return msg


def send_telegram_message(text: str) -> bool:
    if not ENABLE_TELEGRAM_ALERTS or not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "Markdown",
        "disable_web_page_preview": True,
        "disable_notification": False,
    }
    try:
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            url, data=data, headers={"Content-Type": "application/json"}, method="POST"
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"[Notifications Error Telegram] {e}")
        return False


def send_ntfy_message(title: str, text: str) -> bool:
    if not ENABLE_NTFY_ALERTS or not NTFY_TOPIC:
        return False
    url = f"https://ntfy.sh/{NTFY_TOPIC}"
    try:
        clean_text = text.replace("*", "").replace("`", "")
        req = urllib.request.Request(
            url,
            data=clean_text.encode("utf-8"),
            headers={
                "Title": title.encode("latin-1", "replace").decode("latin-1"),
                "Priority": "urgent",
                "Tags": "gem,chart_with_upwards_trend",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status == 200
    except Exception as e:
        print(f"[Notifications Error ntfy] {e}")
        return False


def notify_signal(s: dict) -> bool:
    try:
        from engine.options_selector import fetch_live_option_contract
        live_spec = fetch_live_option_contract(
            s.get("ticker", "BAC"),
            s.get("direction", "PUT"),
            float(s.get("close", 0.0)),
        )
        if live_spec:
            s = {**s, **live_spec}
    except Exception as e:
        print(f"[Options Selector Notify Warning] {e}")

    msg = format_signal_message(s)
    emoji, _ = get_strategy_emoji_and_badge(s.get("rule", ""), s.get("direction", "CALL"))
    title = f"[GEMINI] {emoji} {s.get('direction', 'SEÑAL')} {s.get('ticker', '')} ({s.get('rule', '')})"

    sent_tg = send_telegram_message(msg)
    sent_ntfy = send_ntfy_message(title, msg)
    if sent_tg or sent_ntfy:
        print(f"[Gemini Notificación Enviada] {s.get('ticker')} · {s.get('direction')} · {s.get('rule')}")
        return True
    return False


def load_sent_alerts() -> set:
    if os.path.exists(ALERTS_TRACKER_FILE):
        try:
            with open(ALERTS_TRACKER_FILE, "r", encoding="utf-8") as f:
                return set(json.load(f))
        except Exception:
            return set()
    return set()


def save_sent_alerts(sent_set: set):
    os.makedirs(os.path.dirname(ALERTS_TRACKER_FILE), exist_ok=True)
    try:
        with open(ALERTS_TRACKER_FILE, "w", encoding="utf-8") as f:
            json.dump(list(sent_set), f, indent=2)
    except Exception as e:
        print(f"[Notifications Error Save] {e}")


_INITIALIZED = False


def check_and_notify_new_signals(all_signals: list):
    global _INITIALIZED
    sent_set = load_sent_alerts()
    now_ny = datetime.now(ZoneInfo("America/New_York"))
    now_utc_ts = int(datetime.now(ZoneInfo("UTC")).timestamp())

    is_weekday = now_ny.weekday() < 5
    is_market_window = (
        (now_ny.hour > 9 or (now_ny.hour == 9 and now_ny.minute >= 30))
        and (now_ny.hour < 15 or (now_ny.hour == 15 and now_ny.minute <= 58))
    )
    market_is_open = is_weekday and is_market_window

    if not _INITIALIZED and not os.path.exists(ALERTS_TRACKER_FILE):
        for s in all_signals:
            sent_set.add(f"{s['ticker']}_{s['timestamp']}_{s['rule']}")
        save_sent_alerts(sent_set)
        _INITIALIZED = True
        print(f"[Gemini Notifications] Historial inicializado ({len(sent_set)} señales registradas).")
        return

    _INITIALIZED = True
    new_found = False
    for s in all_signals:
        sig_id = f"{s['ticker']}_{s['timestamp']}_{s['rule']}"
        if sig_id in sent_set:
            continue

        sig_dt = s.get("datetime")
        is_today = False
        if sig_dt:
            try:
                sig_date = datetime.fromisoformat(sig_dt).date() if isinstance(sig_dt, str) else sig_dt.date()
                is_today = (sig_date == now_ny.date())
            except Exception:
                pass

        age_seconds = now_utc_ts - s.get("timestamp", 0)
        is_fresh = (0 <= age_seconds <= 4200)

        if market_is_open and is_today and is_fresh:
            notify_signal(s)
        sent_set.add(sig_id)
        new_found = True

    if new_found:
        save_sent_alerts(sent_set)
