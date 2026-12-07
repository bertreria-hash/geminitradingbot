# data/provider.py
# Proveedor unificado de datos para el bot de trading 1h (Alpaca + fallback yfinance)

import time
import pandas as pd
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
import yfinance as yf

from config import ALPACA_KEY, ALPACA_SECRET, DAYS_HISTORY

# Cache en memoria: {(symbol, days): (timestamp, df)}
_CACHE = {}
CACHE_TTL_SECONDS = 15  # 15 segundos de vigencia para máxima rapidez en tiempo real


def get_hourly_bars(symbol: str, days: int = DAYS_HISTORY, force_refresh: bool = False) -> pd.DataFrame:
    """
    Obtiene las barras de 1 hora para el símbolo especificado en horario regular de NY (RTH).
    Retorna DataFrame con columnas: ['datetime', 'open', 'high', 'low', 'close', 'volume', 'timestamp_sec']
    """
    cache_key = (symbol, days)
    now_ts = time.time()

    if not force_refresh and cache_key in _CACHE:
        cached_time, cached_df = _CACHE[cache_key]
        if now_ts - cached_time < CACHE_TTL_SECONDS:
            return cached_df.copy()

    df = None
    # 1. Intentar con Alpaca (con 2 intentos por si hay corte momentáneo de red)
    for attempt in range(2):
        try:
            client = StockHistoricalDataClient(ALPACA_KEY, ALPACA_SECRET)
            end = datetime.now(ZoneInfo("UTC"))
            start = end - timedelta(days=days)

            req = StockBarsRequest(
                symbol_or_symbols=symbol,
                timeframe=TimeFrame.Hour,
                start=start,
                end=end,
                feed="iex"
            )
            bars_df = client.get_stock_bars(req).df
            if not bars_df.empty:
                df = bars_df.reset_index()
                # Renombrar columnas si es necesario
                if "timestamp" in df.columns:
                    df.rename(columns={"timestamp": "datetime"}, inplace=True)
                df["datetime"] = pd.to_datetime(df["datetime"])
                if df["datetime"].dt.tz is None:
                    df["datetime"] = df["datetime"].dt.tz_localize("UTC")
                df["datetime"] = df["datetime"].dt.tz_convert("America/New_York")

                # Filtrar solo velas de sesión regular (Alpaca horas 9 a 15)
                df["hour"] = df["datetime"].dt.hour
                df = df[(df["hour"] >= 9) & (df["hour"] <= 15)].copy()
                df = df.reset_index(drop=True)
                break
        except Exception as e:
            if attempt == 1:
                print(f"[Provider] Aviso: Alpaca falló para {symbol} ({e}), usando yfinance como respaldo...")
            time.sleep(0.5)

    # 2. Fallback con yfinance si Alpaca no obtuvo datos
    if df is None or df.empty:
        try:
            period = f"{min(days, 720)}d"
            yf_df = yf.download(symbol, period=period, interval="1h", auto_adjust=True, progress=False)
            if not yf_df.empty:
                yf_df = yf_df.reset_index()
                if isinstance(yf_df.columns, pd.MultiIndex):
                    yf_df.columns = [c[0].lower() for c in yf_df.columns]
                else:
                    yf_df.columns = [str(c).lower() for c in yf_df.columns]
                if "datetime" not in yf_df.columns:
                    yf_df.rename(columns={yf_df.columns[0]: "datetime"}, inplace=True)
                yf_df["datetime"] = pd.to_datetime(yf_df["datetime"])
                if yf_df["datetime"].dt.tz is None:
                    yf_df["datetime"] = yf_df["datetime"].dt.tz_localize("UTC")
                yf_df["datetime"] = yf_df["datetime"].dt.tz_convert("America/New_York")
                yf_df["hour"] = yf_df["datetime"].dt.hour
                df = yf_df[(yf_df["hour"] >= 9) & (yf_df["hour"] <= 15)].copy().reset_index(drop=True)
        except Exception as e2:
            print(f"[Provider] Error crítico: yfinance también falló para {symbol} ({e2})")

    if df is None or df.empty:
        raise ValueError(f"No se pudieron obtener barras de 1h para {symbol}")

    df = df[["datetime", "open", "high", "low", "close", "volume"]].copy()
    df.dropna(subset=["close"], inplace=True)
    df = df.reset_index(drop=True)

    # -------------------------------------------------------------------------
    # FILTRO ESTRICTO: Velas cerradas + regla de última vela 15:55 NY (21:55 ES)
    # Velas normales (09:30 a 15:00 NY): exigen 100% de cierre en punto.
    # Última vela del día (15:00 a 16:00 NY): se evalúa a las 15:55 NY (21:55 ES)
    # para dar 5 minutos de margen operativo real antes de que cierre Wall Street.
    # -------------------------------------------------------------------------
    now_ny = datetime.now(ZoneInfo("America/New_York"))
    def is_candle_closed(dt: datetime) -> bool:
        if dt.hour == 15:
            close_dt = dt.replace(minute=55, second=0, microsecond=0)
        else:
            close_dt = dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        return now_ny >= close_dt

    df = df[df["datetime"].apply(is_candle_closed)].copy().reset_index(drop=True)

    # Añadir timestamp en segundos enteros (UTC epoch) para Lightweight Charts
    df["timestamp_sec"] = df["datetime"].apply(lambda dt: int(dt.timestamp()))

    _CACHE[cache_key] = (now_ts, df.copy())
    return df
