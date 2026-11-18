"""Forma válida del JSON `Partido.detalle`.

El Livescore lee este JSON como fuente de verdad, así que se valida al guardar:
una clave mal escrita o un tipo equivocado no debe llegar a la pantalla pública.

Lados: "A" es `equipo_a` (local), "B" es `equipo_b` (visita).
"""

from copy import deepcopy

from django.core.exceptions import ValidationError

LADOS = ('A', 'B')
# `equipo` de la incidencia es el equipo del jugador involucrado (en AUTOGOL, el que lo comete).
INCIDENCIAS_FUTBOL = ('GOL', 'AUTOGOL', 'PENAL', 'AMARILLA', 'ROJA')

PLANTILLAS = {
    'futbol': {'goles_a': 0, 'goles_b': 0, 'incidencias': []},
    'voley': {'set_actual': 1, 'sets_a': 0, 'sets_b': 0, 'parciales': []},
}


def plantilla(tipo):
    return deepcopy(PLANTILLAS[tipo])


def es_walkover(detalle):
    return isinstance(detalle, dict) and 'walkover' in detalle


# --- piezas ---------------------------------------------------------------

def _objeto(valor, nombre, obligatorias, opcionales=()):
    if not isinstance(valor, dict):
        raise ValidationError(f'«{nombre}» debe ser un objeto JSON.')
    faltan = set(obligatorias) - valor.keys()
    sobran = valor.keys() - set(obligatorias) - set(opcionales)
    if faltan:
        raise ValidationError(f'«{nombre}»: faltan las claves {sorted(faltan)}.')
    if sobran:
        raise ValidationError(f'«{nombre}»: claves no reconocidas {sorted(sobran)}.')


def _entero(valor, nombre, minimo=0, maximo=None):
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ValidationError(f'«{nombre}» debe ser un número entero.')
    if valor < minimo or (maximo is not None and valor > maximo):
        rango = f'≥ {minimo}' if maximo is None else f'entre {minimo} y {maximo}'
        raise ValidationError(f'«{nombre}» debe ser {rango}.')


def _texto(valor, nombre, vacio=False):
    if not isinstance(valor, str) or (not vacio and not valor.strip()):
        raise ValidationError(f'«{nombre}» debe ser un texto{"" if vacio else " no vacío"}.')


def _lado(valor, nombre):
    if valor not in LADOS:
        raise ValidationError(f'«{nombre}» debe ser "A" o "B".')


def _lista(valor, nombre):
    if not isinstance(valor, list):
        raise ValidationError(f'«{nombre}» debe ser una lista.')


def _sin_repetidos(items, clave, nombre):
    vistos = [i[clave] for i in items]
    if len(vistos) != len(set(vistos)):
        raise ValidationError(f'«{nombre}» tiene «{clave}» repetido.')


# --- por deporte ----------------------------------------------------------

def _validar_futbol(d):
    _objeto(d, 'detalle', ['goles_a', 'goles_b', 'incidencias'])
    _entero(d['goles_a'], 'goles_a')
    _entero(d['goles_b'], 'goles_b')
    _lista(d['incidencias'], 'incidencias')
    for i in d['incidencias']:
        _objeto(i, 'incidencia', ['equipo', 'tipo', 'minuto'], ['jugador'])
        _lado(i['equipo'], 'incidencia.equipo')
        if i['tipo'] not in INCIDENCIAS_FUTBOL:
            raise ValidationError(f'«incidencia.tipo» debe ser uno de {list(INCIDENCIAS_FUTBOL)}.')
        _entero(i['minuto'], 'incidencia.minuto', 0, 150)
        if 'jugador' in i:
            _texto(i['jugador'], 'incidencia.jugador')


def _validar_voley(d):
    _objeto(d, 'detalle', ['set_actual', 'sets_a', 'sets_b', 'parciales'])
    _entero(d['set_actual'], 'set_actual', 1)
    _entero(d['sets_a'], 'sets_a')
    _entero(d['sets_b'], 'sets_b')
    _lista(d['parciales'], 'parciales')
    for p in d['parciales']:
        _objeto(p, 'parcial', ['set', 'puntos_a', 'puntos_b'])
        _entero(p['set'], 'parcial.set', 1)
        _entero(p['puntos_a'], 'parcial.puntos_a')
        _entero(p['puntos_b'], 'parcial.puntos_b')
    _sin_repetidos(d['parciales'], 'set', 'parciales')
    # sets_a + sets_b cuentan solo sets completos; como mucho un set queda en juego.
    completos = d['sets_a'] + d['sets_b']
    if not len(d['parciales']) - 1 <= completos <= len(d['parciales']):
        raise ValidationError(
            '«sets_a» + «sets_b» cuentan solo sets completos: deben igualar la cantidad de parciales, '
            'o ser uno menos si hay un set en juego.'
        )


def _validar_walkover(d):
    """`walkover` es el lado que GANA por walkover (el rival no se presentó)."""
    _objeto(d, 'detalle', ['walkover'], ['notas_arbitro'])
    _lado(d['walkover'], 'walkover')
    if 'notas_arbitro' in d:
        _texto(d['notas_arbitro'], 'notas_arbitro', vacio=True)


VALIDADORES = {'futbol': _validar_futbol, 'voley': _validar_voley}


def validar_detalle(tipo, detalle):
    """Lanza ValidationError si `detalle` no es un resultado válido para el deporte `tipo`."""
    if es_walkover(detalle):
        _validar_walkover(detalle)
    else:
        VALIDADORES[tipo](detalle)


# --- lectura --------------------------------------------------------------

def lado_ganador(tipo, detalle):
    """"A", "B" o None si el detalle no decide (empate o sin resultado)."""
    if es_walkover(detalle):
        return detalle['walkover']
    a, b = {
        'futbol': ('goles_a', 'goles_b'),
        'voley': ('sets_a', 'sets_b'),
    }[tipo]
    if detalle[a] == detalle[b]:
        return None
    return 'A' if detalle[a] > detalle[b] else 'B'
