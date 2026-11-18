"""Reglas de juego que dependen del tipo de fase (vóley).

El JSON de vóley trae `sets_a`, `sets_b` y `set_actual`, pero salen de los
parciales: aquí se calculan y `Partido.clean()` exige que coincidan.
"""

from django.core.exceptions import ValidationError

# Vóley: al mejor de 3 sets, se gana con el objetivo de puntos y 2 de ventaja.
SETS_PARA_GANAR = 2
SETS_MAXIMOS = 3
VENTAJA_SET = 2
OBJETIVO_SET = {
    'grupo': (20, 20, 15),
    'eliminatoria': (25, 25, 15),
}


def set_terminado(puntos_a, puntos_b, objetivo):
    return max(puntos_a, puntos_b) >= objetivo and abs(puntos_a - puntos_b) >= VENTAJA_SET


def set_posible(puntos_a, puntos_b, objetivo):
    """Un set terminado solo puede acabar con `objetivo` puntos o con 2 más que el rival."""
    if not set_terminado(puntos_a, puntos_b, objetivo):
        return True
    return max(puntos_a, puntos_b) == max(objetivo, min(puntos_a, puntos_b) + VENTAJA_SET)


def resumen_voley(parciales, tipo_fase):
    """Deriva sets_a, sets_b, set_actual y si el partido terminó. Lanza ValidationError si los parciales no son posibles."""
    parciales = sorted(parciales, key=lambda p: p['set'])
    if [p['set'] for p in parciales] != list(range(1, len(parciales) + 1)):
        raise ValidationError('Los sets deben numerarse 1, 2, 3… sin saltos.')

    sets_a = sets_b = 0
    for i, p in enumerate(parciales):
        if max(sets_a, sets_b) == SETS_PARA_GANAR:
            raise ValidationError(f'El partido ya estaba decidido: sobra el set {p["set"]}.')
        if p['set'] > SETS_MAXIMOS:
            raise ValidationError(f'El partido es al mejor de {SETS_MAXIMOS} sets.')
        objetivo = OBJETIVO_SET[tipo_fase][p['set'] - 1]
        a, b = p['puntos_a'], p['puntos_b']
        if not set_posible(a, b, objetivo):
            raise ValidationError(
                f'Set {p["set"]}: {a}-{b} no es posible (se gana con {objetivo} puntos y {VENTAJA_SET} de ventaja).'
            )
        if set_terminado(a, b, objetivo):
            sets_a += a > b
            sets_b += b > a
        elif i < len(parciales) - 1:
            raise ValidationError(f'El set {p["set"]} no terminó pero hay sets posteriores.')

    terminado = max(sets_a, sets_b) == SETS_PARA_GANAR
    completos = sets_a + sets_b
    return {
        'sets_a': sets_a,
        'sets_b': sets_b,
        'set_actual': completos if terminado else completos + 1,
        'terminado': terminado,
    }
