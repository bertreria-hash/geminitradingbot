# backtest/runner.py
# Runner de backtest para las estrategias del bot

import os
import pandas as pd
from config import TICKERS, DAYS_HISTORY
from bot_1h import run_ticker, ACTIVE_STRATEGIES


def main():
    print("=" * 60)
    print("Ejecutando Backtest 1H · Estrategia 1: MM40")
    print("=" * 60)

    all_signals = []
    for ticker in TICKERS:
        try:
            sigs, _ = run_ticker(ticker, days=DAYS_HISTORY, force_refresh=True)
            all_signals.extend(sigs)
            print(f"[{ticker}] {len(sigs)} señales")
        except Exception as e:
            print(f"[{ticker}] Error: {e}")

    out_df = pd.DataFrame(all_signals)
    os.makedirs("output", exist_ok=True)
    out_path = "output/signals.csv"
    out_df.to_csv(out_path, index=False)
    print(f"\nTotal: {len(out_df)} señales guardadas en {out_path}")


if __name__ == "__main__":
    main()
