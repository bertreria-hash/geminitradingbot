import numpy as np
import pandas as pd
from config import RSI_PERIOD


def add_moving_averages(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["mm20"] = df["close"].rolling(20).mean()
    df["mm40"] = df["close"].rolling(40).mean()
    df["mm100"] = df["close"].rolling(100).mean()
    df["mm200"] = df["close"].rolling(200).mean()

    delta = df["close"].diff()
    gain = delta.clip(lower=0).rolling(RSI_PERIOD).mean()
    loss = (-delta.clip(upper=0)).rolling(RSI_PERIOD).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi14"] = 100.0 - (100.0 / (1.0 + rs))
    return df
