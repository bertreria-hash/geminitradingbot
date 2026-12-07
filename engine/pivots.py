def find_pivots(df, left=3, right=3):
    highs, lows = [], []
    n = len(df)
    for i in range(left, n - right):
        window_high = df["high"].iloc[i - left:i + right + 1]
        window_low = df["low"].iloc[i - left:i + right + 1]
        if df["high"].iloc[i] == window_high.max():
            highs.append((i, float(df["high"].iloc[i])))
        if df["low"].iloc[i] == window_low.min():
            lows.append((i, float(df["low"].iloc[i])))
    return highs, lows
