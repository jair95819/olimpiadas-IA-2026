"""Estadísticas de jugadores (goles, asistencias, tarjetas) sacadas de las incidencias de los partidos.

No hay tabla propia: `Partido.detalle` es la fuente de verdad, así que se cuenta desde ahí. Solo cuentan las incidencias
que nombran a un jugador (las anónimas y las anuladas no suman a nadie). Un AUTOGOL no es gol de quien lo comete.
"""

from collections import Counter

from django.db.models import Q

from . import detalle as dj
from .models import Jugador, Partido

# nombre de la tabla: (clave de la incidencia que nombra al jugador, tipos que cuentan)
TABLAS = {
    'goles': ('jugador', ('GOL', 'PENAL')),
    'asistencias': ('asistencia', ('GOL',)),
    'amarillas': ('jugador', ('AMARILLA',)),
    'rojas': ('jugador', ('ROJA',)),
}


def contadas(detalle):
    """(tabla, id del jugador) por cada incidencia del detalle que suma a una estadística. Un walkover no suma nada."""
    if dj.es_walkover(detalle):
        return
    for incidencia in detalle.get('incidencias', ()):
        if incidencia.get('anulada'):
            continue
        for nombre, (clave, tipos) in TABLAS.items():
            if incidencia['tipo'] in tipos and clave in incidencia:
                yield nombre, incidencia[clave]


def _posiciones(totales):
    """[(jugador_id, total, posicion)] de más a menos; los empatados comparten posición (1, 1, 3…)."""
    ordenados = sorted(totales.items(), key=lambda par: -par[1])
    filas, previo = [], None
    for n, (jugador_id, total) in enumerate(ordenados, 1):
        posicion = filas[-1][2] if total == previo else n
        filas.append((jugador_id, total, posicion))
        previo = total
    return filas


def estadisticas(disciplina=None, genero=None):
    """{tabla: [{posicion, jugador, total}]} de los jugadores con al menos uno. Orden: total, y a igualdad el nombre."""
    partidos = Partido.objects.all()
    if disciplina is not None:
        partidos = partidos.filter(fase_grupo__disciplina_id=disciplina)
    if genero is not None:
        partidos = partidos.filter(fase_grupo__genero=genero)

    contadores = {nombre: Counter() for nombre in TABLAS}
    for detalle in partidos.values_list('detalle', flat=True):
        for nombre, jugador_id in contadas(detalle):
            contadores[nombre][jugador_id] += 1

    ids = set().union(*contadores.values())
    jugadores = {j.id: j for j in Jugador.objects.filter(pk__in=ids).select_related('equipo__pais', 'equipo__ciclo')}
    resultado = {}
    for nombre, totales in contadores.items():
        # Primero por nombre, luego (estable) por total: a igualdad queda el orden alfabético.
        alfabetico = sorted(totales, key=lambda jid: jugadores[jid].nombre)
        filas = _posiciones({jid: totales[jid] for jid in alfabetico})
        resultado[nombre] = [
            {'posicion': posicion, 'jugador': jugadores[jid], 'equipo': jugadores[jid].equipo, 'total': total}
            for jid, total, posicion in filas
        ]
    return resultado


def resumen_de_plantel(equipo):
    """{id del jugador: {partidos, goles, asistencias}} de cada jugador del equipo (quien no jugó queda en 0).

    Partido jugado: el equipo ya empezó el partido (en vivo o finalizado, no un walkover) y el jugador salió de titular o
    entró como suplente (un CAMBIO que lo nombra en `entra`). Convocado que no entró no cuenta.
    """
    resumen = {j.id: {'partidos': 0, 'goles': 0, 'asistencias': 0} for j in equipo.jugadores.all()}
    partidos = (
        Partido.objects.filter(Q(equipo_a=equipo) | Q(equipo_b=equipo))
        .exclude(estado=Partido.Estado.PROGRAMADO)
        .prefetch_related('alineacion')
    )
    for partido in partidos:
        if dj.es_walkover(partido.detalle):
            continue
        entraron = {i['entra'] for i in partido.detalle.get('incidencias', ()) if i['tipo'] == 'CAMBIO' and not i.get('anulada')}
        for a in partido.alineacion.all():
            if a.jugador_id in resumen and (a.titular or a.jugador_id in entraron):
                resumen[a.jugador_id]['partidos'] += 1
        for tabla, jugador_id in contadas(partido.detalle):
            if jugador_id in resumen and tabla in ('goles', 'asistencias'):
                resumen[jugador_id][tabla] += 1
    return resumen

