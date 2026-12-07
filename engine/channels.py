import numpy as np
from .pivots import find_pivots


def fit_line(points):
    xs = np.array([p[0] for p in points], dtype=float)
    ys = np.array([p[1] for p in points], dtype=float)
    slope, intercept = np.polyfit(xs, ys, 1)
    return slope, intercept


def classify_channel(df, left=3, right=3):
    highs, lows = find_pivots(df, left, right)
    if len(highs) < 2 or len(lows) < 2:
        return {"type": "indefinido", "position": "desconocida"}

    s_up, i_up = fit_line(highs[-2:])
    s_dn, i_dn = fit_line(lows[-2:])

    if s_up < 0 and s_dn < 0:
        ctype = "bajista"
    elif s_up > 0 and s_dn > 0:
        ctype = "alcista"
    else:
        ctype = "lateral"

    idx = len(df) - 1
    up_line = s_up * idx + i_up
    dn_line = s_dn * idx + i_dn
    close = float(df["close"].iloc[-1])

    if close > up_line:
        pos = "fuera_arriba"
    elif close < dn_line:
        pos = "fuera_abajo"
    else:
        pos = "dentro"

    return {
        "type": ctype,
        "position": pos,
        "up_line": up_line,
        "dn_line": dn_line,
        "slope_up": s_up,
        "slope_dn": s_dn,
    }
