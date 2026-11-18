"""Forma válida del JSON `Partido.detalle`.

El Livescore lee este JSON como fuente de verdad, así que se valida al guardar:
una clave mal escrita o un tipo equivocado no debe llegar a la pantalla pública.

Lados: "A" es `equipo_a` (local), "B" es `equipo_b` (visita).
"""

from copy import deepcopy

from django.core.exceptions import ValidationError

from . import reloj as reloj_futbol
from .reglas import SETS_MAXIMOS

LADOS = ('A', 'B')
# Incidencias: `equipo` es el equipo del jugador involucrado (en AUTOGOL, el que lo comete).
# `jugador` es el id de un `Jugador` de la alineación de ese equipo; sin él, la incidencia es anónima.
# En un CAMBIO, `jugador` es el que sale y `entra` el que entra: los dos son obligatorios.
# En un GOL (solo fútbol), `asistencia` es el jugador que dio el pase: opcional, del mismo equipo y distinto del goleador.
# Que los jugadores estén en la alineación lo comprueba `Partido.clean()`: aquí no hay base de datos.
# El «cuándo» depende del deporte. Fútbol: `minuto` (0 a 30: dos tiempos de 15) y, si cayó en tiempo adicional, `adicional`
# (minutos pasados del 15 o del 30: 15+2'); lo toma solo del reloj del partido (`torneo/reloj.py`). Vóley: el set y el
# marcador de ese set en ese momento.
# PENAL es el gol de penal; PENAL_SANCIONADO es el penal que pitó el árbitro (del equipo, sin jugador; no cambia el marcador:
# si se convierte, se registra además el gol de penal).
INCIDENCIAS_FUTBOL = ('GOL', 'AUTOGOL', 'PENAL', 'PENAL_SANCIONADO', 'AMARILLA', 'ROJA', 'CAMBIO')
# Anular una incidencia de fútbol no la borra: queda marcada `anulada: true` y se anota una incidencia nueva ANULACION
# («Gol anulado», «Tarjeta amarilla anulada»…) con `anula` (el tipo anulado), la `razon` (opcional) y el jugador de la anulada.
# Una incidencia anulada no cuenta: ni en el marcador, ni en las estadísticas, ni en los cambios.
TIPOS_FUTBOL = INCIDENCIAS_FUTBOL + ('ANULACION',)
RAZONES_ANULACION = {
    'FALTA_PREVIA': 'Falta previa al gol', 'MANO': 'Mano', 'FUERA_DE_JUEGO': 'Fuera de juego', 'VAR': 'Revisión VAR',
}
# Qué razones se ofrecen según lo que se anula (las de un gol no tienen sentido en una tarjeta o en un cambio).
_DE_GOL = tuple(RAZONES_ANULACION)
RAZONES_DE = {
    'GOL': _DE_GOL, 'PENAL': _DE_GOL, 'AUTOGOL': _DE_GOL, 'PENAL_SANCIONADO': ('VAR',),
    'AMARILLA': ('VAR',), 'ROJA': ('VAR',), 'CAMBIO': (),
}
# Vóley: amarilla = amonestación; roja = penalización (punto para el rival); expulsión = fuera lo que queda del set;
# descalificación = fuera lo que queda del partido; TIEMPO es del equipo, no lleva jugador.
INCIDENCIAS_VOLEY = ('AMARILLA', 'ROJA', 'EXPULSION', 'DESCALIFICACION', 'CAMBIO', 'TIEMPO')

CLAVES_DE_JUGADOR = ('jugador', 'entra', 'asistencia')

PLANTILLAS = {
    'futbol': {'goles_a': 0, 'goles_b': 0, 'incidencias': []},
    'voley': {'set_actual': 1, 'sets_a': 0, 'sets_b': 0, 'parciales': [], 'incidencias': []},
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


def _validar_incidencia(i, tipos, momento):
    """`momento` = (claves, opcionales, validar): las claves del «cuándo» de ese deporte, las que pueden faltar y cómo comprobarlas."""
    claves, opcionales, validar = momento
    _objeto(i, 'incidencia', ['equipo', 'tipo', *claves], ['jugador', 'entra', 'asistencia', *opcionales])
    _lado(i['equipo'], 'incidencia.equipo')
    if i['tipo'] not in tipos:
        raise ValidationError(f'«incidencia.tipo» debe ser uno de {list(tipos)}.')
    validar(i)
    for clave in ('jugador', 'entra', 'asistencia'):
        if clave in i:
            _entero(i[clave], f'incidencia.{clave}', 1)
    if 'asistencia' in i:
        if i['tipo'] != 'GOL':
            raise ValidationError('Solo un gol lleva «asistencia».')
        if 'jugador' not in i:
            raise ValidationError('Un gol con «asistencia» necesita al goleador («jugador»).')
        if i['asistencia'] == i['jugador']:
            raise ValidationError('El goleador y quien da la asistencia deben ser distintos.')
    if i['tipo'] == 'CAMBIO':
        if 'jugador' not in i or 'entra' not in i:
            raise ValidationError('Un cambio necesita «jugador» (el que sale) y «entra» (el que entra).')
        if i['jugador'] == i['entra']:
            raise ValidationError('En un cambio, el que sale y el que entra deben ser distintos.')
    elif 'entra' in i:
        raise ValidationError('Solo un cambio lleva «entra».')
    if i['tipo'] == 'TIEMPO' and 'jugador' in i:
        raise ValidationError('Un tiempo muerto es del equipo: no lleva «jugador».')
    if i['tipo'] == 'PENAL_SANCIONADO' and 'jugador' in i:
        raise ValidationError('Un penal sancionado es del equipo: no lleva «jugador».')


def _momento_voley(i):
    _entero(i['set'], 'incidencia.set', 1, SETS_MAXIMOS)
    _entero(i['puntos_a'], 'incidencia.puntos_a')
    _entero(i['puntos_b'], 'incidencia.puntos_b')


def _momento_futbol(i):
    _entero(i['minuto'], 'incidencia.minuto', 0, reloj_futbol.MINUTOS_DE_PARTIDO)
    if i['tipo'] == 'ANULACION':
        if i.get('anula') not in INCIDENCIAS_FUTBOL:
            raise ValidationError(f'Una anulación dice qué anula («anula»: uno de {list(INCIDENCIAS_FUTBOL)}).')
        if 'razon' in i and i['razon'] not in RAZONES_ANULACION:
            raise ValidationError(f'«incidencia.razon» debe ser una de {list(RAZONES_ANULACION)}.')
        if 'anulada' in i:
            raise ValidationError('Una anulación no se anula.')
    else:
        for clave in ('anula', 'razon'):
            if clave in i:
                raise ValidationError(f'Solo una anulación lleva «{clave}».')
        if 'anulada' in i and i['anulada'] is not True:
            raise ValidationError('«incidencia.anulada» solo puede ser true.')
    if 'adicional' in i:
        _entero(i['adicional'], 'incidencia.adicional', 1, reloj_futbol.MAX_ADICIONAL)
        if i['minuto'] not in (reloj_futbol.MINUTOS_POR_TIEMPO, reloj_futbol.MINUTOS_DE_PARTIDO):
            raise ValidationError(
                f'El tiempo adicional se anota pasado el minuto {reloj_futbol.MINUTOS_POR_TIEMPO} o el {reloj_futbol.MINUTOS_DE_PARTIDO}.'
            )


MOMENTO_FUTBOL = (['minuto'], ['adicional', 'anulada', 'anula', 'razon'], _momento_futbol)
MOMENTO_VOLEY = (['set', 'puntos_a', 'puntos_b'], [], _momento_voley)


# --- por deporte ----------------------------------------------------------

def _validar_futbol(d):
    # `reloj` es opcional: los partidos anteriores al reloj, o sin empezar, no lo tienen.
    _objeto(d, 'detalle', ['goles_a', 'goles_b', 'incidencias'], ['reloj'])
    _entero(d['goles_a'], 'goles_a')
    _entero(d['goles_b'], 'goles_b')
    if 'reloj' in d:
        reloj_futbol.validar(d['reloj'])
    _lista(d['incidencias'], 'incidencias')
    for i in d['incidencias']:
        _validar_incidencia(i, TIPOS_FUTBOL, MOMENTO_FUTBOL)


def _validar_voley(d):
    _objeto(d, 'detalle', ['set_actual', 'sets_a', 'sets_b', 'parciales', 'incidencias'])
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
    _lista(d['incidencias'], 'incidencias')
    for i in d['incidencias']:
        _validar_incidencia(i, INCIDENCIAS_VOLEY, MOMENTO_VOLEY)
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

def jugadores_en_incidencias(detalle):
    """Ids de `Jugador` que nombran las incidencias del detalle (los que salen, los que entran y quienes asisten)."""
    if not isinstance(detalle, dict) or es_walkover(detalle):
        return set()
    return {i[clave] for i in detalle.get('incidencias', ()) for clave in CLAVES_DE_JUGADOR if clave in i}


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
