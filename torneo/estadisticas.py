"""Estadísticas de jugadores (goles, asistencias, tarjetas) sacadas de las incidencias de los partidos.

No hay tabla propia: `Partido.detalle` es la fuente de verdad, así que se cuenta desde ahí. Solo cuentan las incidencias
que nombran a un jugador; las anónimas no suman a nadie. Un AUTOGOL no es gol de quien lo comete.
"""

from collections import Counter

from . import detalle as dj
from .models import Jugador, Partido

# nombre de la tabla: (clave de la incidencia que nombra al jugador, tipos que cuentan)
TABLAS = {
    'goles': ('jugador', ('GOL', 'PENAL')),
    'asistencias': ('asistencia', ('GOL',)),
    'amarillas': ('jugador', ('AMARILLA',)),
    'rojas': ('jugador', ('ROJA',)),
}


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
        if dj.es_walkover(detalle):
            continue
        for incidencia in detalle.get('incidencias', ()):
            for nombre, (clave, tipos) in TABLAS.items():
                if incidencia['tipo'] in tipos and clave in incidencia:
                    contadores[nombre][incidencia[clave]] += 1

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
