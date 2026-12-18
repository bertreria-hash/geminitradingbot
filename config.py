# config.py
# Configuración global para GEMINITRADINGBOT (Suite Élite 1H · PM100/PM200/RSI + Canal Libre)

# 7 Tickers sin solapamiento con GrialTrading (sin BAC ni SLV):
#   - Todos <= 3.5%-4.0% OTM con Ask <= $0.75 en CALL y PUT
#   - Mayor tasa de acierto histórica con las 4 estrategias élite (G1-G4)
TICKERS = ["DKNG", "NFLX", "HL", "AA", "NKE", "CMG", "CLF", "SOFI", "RIVN", "CLSK", "APLD", "IREN", "WULF", "CIFR"]
PUT_ONLY_TICKERS = {"IREN"}

# Días de histórico para calcular PM200 desde septiembre y mostrar gráfico completo
DAYS_HISTORY = 140

# Alpaca API (Credenciales)
ALPACA_KEY = "PKY7JEMHUP2DTGC2O6JRKYVBIL"
ALPACA_SECRET = "4HTAbku5sSLXedthNtsbp9KN42Khovu9eDuuL1ULfHbG"

# Parámetros globales de estrategias élite 1H
COOLDOWN_BARS = 10            # Cooldown unificado por dirección (evita señales solapadas)
MIN_HOUR_NY = 10              # No operar en la vela inicial caótica de 09:30 (solo >= 11:00 NY cierre)
MAX_DISTANCE_FROM_MM40 = 0.025
MAX_UPPER_WICK_RATIO = 0.65
MIN_BODY_PCT = 0.0005
MIN_SOLID_BODY_RATIO = 0.48
RSI_PERIOD = 14
RSI_OVERBOUGHT_PUT = 58.0
RSI_MIN_PUT = 42.0            # Evita disparar PUTs cuando el activo ya está sobrevendido
GAP_TRAP_MIN_PCT = 0.003


def _ticker_guide(step: float = 0.5, target_ask: float = 0.40) -> dict:
    return {
        "premium_range": "$0.20 - $0.75 (máx 4% OTM)",
        "strike_type": "OTM (2.5% - 4.0%)",
        "expiry": "L-M: Viernes / X-J-V: máx. 7 días",
        "exit_limit": "+100% (el doble)",
        "target_ask": target_ask,
        "min_ask": 0.12,
        "max_ask": 0.75,
        "default_otm_pct": 0.032,
        "max_otm_pct": 0.040,
        "strike_step": step,
    }


TICKER_OPTIONS_GUIDE = {
    "DKNG": _ticker_guide(step=0.5, target_ask=0.45),
    "NFLX": _ticker_guide(step=1.0, target_ask=0.55),
    "HL": _ticker_guide(step=0.5, target_ask=0.38),
    "AA": _ticker_guide(step=0.5, target_ask=0.55),
    "NKE": _ticker_guide(step=0.5, target_ask=0.38),
    "CMG": _ticker_guide(step=0.5, target_ask=0.38),
    "CLF": _ticker_guide(step=0.5, target_ask=0.35),
    "SOFI": _ticker_guide(step=0.5, target_ask=0.35),
    "RIVN": _ticker_guide(step=0.5, target_ask=0.40),
    "CLSK": _ticker_guide(step=0.5, target_ask=0.30),
    "APLD": _ticker_guide(step=0.5, target_ask=0.60),
    "IREN": _ticker_guide(step=0.5, target_ask=0.55),
    "WULF": _ticker_guide(step=0.5, target_ask=0.45),
    "CIFR": _ticker_guide(step=0.5, target_ask=0.50),
}

# -------------------------------------------------------------------------
# Configuración de Notificaciones Móviles en Tiempo Real (Telegram & Push)
# -------------------------------------------------------------------------
ENABLE_TELEGRAM_ALERTS = True
TELEGRAM_BOT_TOKEN = "8938382118:AAHMxbs1cCnjVDby_lmXTsOuVBXMy3TpOFY"
TELEGRAM_CHAT_ID = "5653982142"

ENABLE_NTFY_ALERTS = True
NTFY_TOPIC = "geminitrading_alertas"
