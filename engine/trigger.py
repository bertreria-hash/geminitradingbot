# engine/trigger.py
# Filtros y disparador común del Seminario Alejandro Cardona

from config import (
    MIN_HOUR_NY,
    MAX_DISTANCE_FROM_MM40,
    MAX_UPPER_WICK_RATIO,
    MIN_BODY_PCT,
)


def is_green_solid(bar, max_wick_ratio=MAX_UPPER_WICK_RATIO) -> bool:
    """
    Comprueba si la vela es verde y sólida:
    - Cierre mayor a la apertura (verde).
    - Cuerpo con tamaño representativo.
    - Sin mecha superior larga (rechaza velas tipo hangar o cola arriba).
      Se aceptan martillos si la mecha está abajo.
    """
    body = bar["close"] - bar["open"]
    if body <= 0:
        return False

    # Evitar velas doji casi sin cuerpo
    if (body / bar["open"]) < MIN_BODY_PCT:
        return False

    upper_wick = bar["high"] - bar["close"]
    return upper_wick <= (body * max_wick_ratio)


def is_red_solid(bar, max_wick_ratio=MAX_UPPER_WICK_RATIO) -> bool:
    """
    Comprueba si la vela es roja y sólida para estrategias de PUT:
    - Cierre menor a la apertura (roja).
    - Cuerpo con tamaño representativo (no doji).
    - Sin mecha inferior larga (rechaza martillos o rechazos de soporte abajo).
    """
    body = bar["open"] - bar["close"]
    if body <= 0:
        return False

    if (body / bar["open"]) < MIN_BODY_PCT:
        return False

    lower_wick = bar["close"] - bar["low"]
    return lower_wick <= (body * max_wick_ratio)


def trigger_filters_call(bar) -> tuple[bool, str]:
    """
    Filtros obligatorios del gatillo para compras de CALL (Bloque 4 del Seminario):
    1. Contexto: 20 sobre 40 (MM20 > MM40).
    2. Horario: Vela que cierra a partir de las 11:00 NY (hora de inicio >= 10:00).
    3. Vela verde sólida cerrada (sin cola arriba).
    4. No estar en 'zona cara' (demasiado alejado por encima de la MM40).
    """
    # 1. Filtro horario: No comprar calls antes de las 11:00 NY
    hour = bar["datetime"].hour
    if hour < MIN_HOUR_NY:
        return False, "Filtro horario: vela anterior a las 11:00 NY"

    # 2. Contexto de tendencia: MM20 sobre MM40
    if not (bar["mm20"] > bar["mm40"]):
        return False, "Contexto no válido: MM20 no está por encima de MM40"

    # 3. Vela verde sólida
    if not is_green_solid(bar):
        return False, "Vela no válida: no es verde sólida o tiene cola arriba"

    # 4. Zona barata vs. Zona cara
    dist_mm40 = (bar["close"] - bar["mm40"]) / bar["mm40"]
    if dist_mm40 > MAX_DISTANCE_FROM_MM40:
        return False, f"Zona cara: precio {dist_mm40*100:.2f}% sobre la MM40 (> {MAX_DISTANCE_FROM_MM40*100}%)"

    return True, "OK"
