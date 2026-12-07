# bot_1h.py
# Motor de señales 1H · GEMINITRADINGBOT (Suite Élite G1–G4)

import os
import pandas as pd
from config import TICKERS, DAYS_HISTORY, COOLDOWN_BARS
from data.provider import get_hourly_bars
from engine.indicators import add_moving_averages
from engine.options_selector import apply_option_specs_to_signals
from engine.strategies import (
    strat_g1_techo_pm100,
    strat_g2_rsi_techo,
    strat_g3_gap_trampa,
    strat_g4_canal_libre_call,
    strat_g5_mm40_libre_call,
)


def run_ticker(ticker: str, days: int = DAYS_HISTORY, force_refresh: bool = False):
    df = get_hourly_bars(ticker, days=days, force_refresh=force_refresh)
    df = add_moving_averages(df)

    signals = []
    last_put_idx = -COOLDOWN_BARS - 1
    last_call_idx = -COOLDOWN_BARS - 1

    for i in range(205, len(df)):
        # Motor PUT con cooldown unificado (prioridad G1 -> G2 -> G3, nunca duplica señales en el mismo giro)
        if i - last_put_idx >= COOLDOWN_BARS:
            res_put = (
                strat_g1_techo_pm100(df, i, ticker=ticker)
                or strat_g2_rsi_techo(df, i, ticker=ticker)
                or strat_g3_gap_trampa(df, i, ticker=ticker)
            )
            if res_put:
                signals.append(res_put)
                last_put_idx = i

        # Motor CALL con cooldown unificado (G4 intacta + G5 MM40 Libre complementaria)
        if i - last_call_idx >= COOLDOWN_BARS:
            res_call = (
                strat_g4_canal_libre_call(df, i, ticker=ticker)
                or strat_g5_mm40_libre_call(df, i, ticker=ticker)
            )
            if res_call:
                signals.append(res_call)
                last_call_idx = i

    signals.sort(key=lambda s: s["timestamp"])
    apply_option_specs_to_signals(signals, enrich_recent_live=False)
    return signals, df


def run_all(force_refresh: bool = False):
    all_signals = []
    for ticker in TICKERS:
        try:
            sigs, _ = run_ticker(ticker, force_refresh=force_refresh)
            all_signals.extend(sigs)
            counts = {
                code: len([s for s in sigs if s["rule"].startswith(code)])
                for code in ("G1", "G2", "G3", "G4", "G5")
            }
            print(f"[{ticker}] {len(sigs)} señales ({counts})")
        except Exception as e:
            print(f"[{ticker}] Error: {e}")

    all_signals.sort(key=lambda s: s["timestamp"], reverse=True)
    return all_signals


def main():
    print("=" * 60)
    print("Iniciando GEMINITRADINGBOT 1H · Suite Élite (G1, G2, G3, G4, G5)")
    print(f"Tickers ({len(TICKERS)}): {', '.join(TICKERS)}")
    print("=" * 60)
    signals = run_all(force_refresh=True)
    os.makedirs("output", exist_ok=True)
    if signals:
        pd.DataFrame(signals).to_csv("output/signals_gemini.csv", index=False)
    print(f"Total señales detectadas: {len(signals)}")


if __name__ == "__main__":
    main()
