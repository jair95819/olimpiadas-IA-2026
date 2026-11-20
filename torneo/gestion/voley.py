"""Vóley: el set en juego y los puntos (al completarse un set empieza el siguiente; el partido es al mejor de 3)."""

from copy import deepcopy

from django.core.exceptions import ValidationError

from .. import detalle as dj
from .. import reglas
from .estado import exigir_en_vivo


def _terminado(parcial, fase_tipo):
    return reglas.set_terminado(parcial['puntos_a'], parcial['puntos_b'], reglas.OBJETIVO_SET[fase_tipo][parcial['set'] - 1])


def set_en_juego(detalle, fase_tipo):
    """(n.º de set, puntos A, puntos B) del set que se está jugando; terminado el partido, el último set."""
    parciales = detalle['parciales']
    if not parciales:
        return 1, 0, 0
    ultimo = parciales[-1]
    if _terminado(ultimo, fase_tipo) and not reglas.resumen_voley(parciales, fase_tipo)['terminado']:
        return ultimo['set'] + 1, 0, 0
    return ultimo['set'], ultimo['puntos_a'], ultimo['puntos_b']


def punto_voley(partido, lado, delta=1):
    """Suma (o quita, con delta=-1) un punto al equipo en el set en juego. Al completarse un set empieza el siguiente."""
    exigir_en_vivo(partido)
    if partido.tipo_deporte != 'voley':
        raise ValidationError('Los puntos son de vóley.')
    if lado not in dj.LADOS:
        raise ValidationError('Elige el equipo.')
    fase_tipo = partido.fase_grupo.tipo
    d = deepcopy(partido.detalle)
    parciales = d['parciales']
    clave = f'puntos_{lado.lower()}'

    if delta > 0:
        if reglas.resumen_voley(parciales, fase_tipo)['terminado']:
            raise ValidationError('El partido ya terminó: un equipo ganó 2 sets. Finalízalo.')
        if parciales and not _terminado(parciales[-1], fase_tipo):
            actual = parciales[-1]
        else:
            actual = {'set': len(parciales) + 1, 'puntos_a': 0, 'puntos_b': 0}
            parciales.append(actual)
        actual[clave] += 1
    else:
        if not parciales:
            raise ValidationError('Todavía no hay puntos que quitar.')
        actual = parciales[-1]
        if actual[clave] == 0:
            raise ValidationError('Ese equipo no tiene puntos en el último set.')
        actual[clave] -= 1
        if actual['puntos_a'] == actual['puntos_b'] == 0:
            parciales.pop()

    resumen = reglas.resumen_voley(parciales, fase_tipo)  # puede lanzar ValidationError
    d.update({'sets_a': resumen['sets_a'], 'sets_b': resumen['sets_b'], 'set_actual': resumen['set_actual']})
    partido.detalle = d
    partido.save()
