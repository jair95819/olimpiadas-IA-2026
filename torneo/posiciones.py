"""Tabla de posiciones de una fase de grupos.

Solo cuentan los partidos finalizados. Los equipos de la tabla son los que aparecen
en algún partido de la fase. El resultado sale del JSON `detalle`, no del campo `ganador`.

Fútbol: ganar 3, empatar 1, perder 0. Desempate: diferencia de goles,
enfrentamientos directos (puntos entre los empatados), goles a favor.
Walkover = victoria por 3-0.

Vóley: ganar 2, perder 0. Desempate: diferencia de sets, enfrentamientos
directos, diferencia de puntos. Walkover = victoria por 2-0 en sets, sin puntos.
(Los desempates de vóley son una propuesta, aún sin confirmar.)
"""

from itertools import groupby

from . import detalle as dj
from .models import FaseGrupo, Partido


class SinTabla(Exception):
    pass


class Futbol:
    @staticmethod
    def vacia():
        return {'pj': 0, 'g': 0, 'e': 0, 'p': 0, 'gf': 0, 'gc': 0, 'pts': 0}

    @staticmethod
    def lados(d):
        if dj.es_walkover(d):
            ga, gb = (3, 0) if d['walkover'] == 'A' else (0, 3)
        else:
            ga, gb = d['goles_a'], d['goles_b']

        def lado(favor, contra):
            g, e, p = int(favor > contra), int(favor == contra), int(favor < contra)
            return {'g': g, 'e': e, 'p': p, 'gf': favor, 'gc': contra, 'pts': 3 * g + e}

        return lado(ga, gb), lado(gb, ga)

    @staticmethod
    def derivar(fila):
        fila['dg'] = fila['gf'] - fila['gc']

    primaria = staticmethod(lambda f: (f['pts'], f['dg']))
    secundaria = staticmethod(lambda f: (f['gf'],))


class Voley:
    @staticmethod
    def vacia():
        return {'pj': 0, 'g': 0, 'p': 0, 'sf': 0, 'sc': 0, 'pf': 0, 'pc': 0, 'pts': 0}

    @staticmethod
    def lados(d):
        if dj.es_walkover(d):
            (sa, sb), (pa, pb) = ((2, 0) if d['walkover'] == 'A' else (0, 2)), (0, 0)
        else:
            sa, sb = d['sets_a'], d['sets_b']
            pa = sum(x['puntos_a'] for x in d['parciales'])
            pb = sum(x['puntos_b'] for x in d['parciales'])

        def lado(sf, sc, pf, pc):
            g = int(sf > sc)
            return {'g': g, 'p': 1 - g, 'sf': sf, 'sc': sc, 'pf': pf, 'pc': pc, 'pts': 2 * g}

        return lado(sa, sb, pa, pb), lado(sb, sa, pb, pa)

    @staticmethod
    def derivar(fila):
        fila['ds'] = fila['sf'] - fila['sc']
        fila['dp'] = fila['pf'] - fila['pc']

    primaria = staticmethod(lambda f: (f['pts'], f['ds']))
    secundaria = staticmethod(lambda f: (f['dp'],))


REGLAS = {'futbol': Futbol, 'voley': Voley}


def posiciones(fase):
    """Lista de filas ordenadas, con 'posicion', 'equipo' y las estadísticas del deporte."""
    if fase.tipo != FaseGrupo.Tipo.GRUPO:
        raise SinTabla('Solo las fases de grupo tienen tabla de posiciones.')
    regla = REGLAS[fase.disciplina.tipo]

    # Un partido con equipos por definir todavía no cuenta para la tabla.
    partidos = list(
        fase.partidos.filter(equipo_a__isnull=False, equipo_b__isnull=False)
        .select_related('equipo_a__pais', 'equipo_a__ciclo', 'equipo_b__pais', 'equipo_b__ciclo')
    )
    filas = {}
    for p in partidos:
        for equipo in (p.equipo_a, p.equipo_b):
            filas.setdefault(equipo.id, {'equipo': equipo, **regla.vacia()})

    jugados = [p for p in partidos if p.estado == Partido.Estado.FINALIZADO]
    for p in jugados:
        for equipo, lado in zip((p.equipo_a, p.equipo_b), regla.lados(p.detalle)):
            fila = filas[equipo.id]
            fila['pj'] += 1
            for clave, valor in lado.items():
                fila[clave] += valor
    for fila in filas.values():
        regla.derivar(fila)

    # Orden estable: nombre del país, luego criterios (reverse=True conserva el orden de los iguales).
    base = sorted(filas.values(), key=lambda f: f['equipo'].pais.nombre)
    base.sort(key=regla.primaria, reverse=True)

    ordenadas, claves = [], []
    for _, grupo in groupby(base, key=regla.primaria):
        grupo = list(grupo)
        directos = _puntos_directos(grupo, jugados, regla) if len(grupo) > 1 else {}
        grupo.sort(key=lambda f: (directos.get(f['equipo'].id, 0), *regla.secundaria(f)), reverse=True)
        for f in grupo:
            ordenadas.append(f)
            claves.append((regla.primaria(f), directos.get(f['equipo'].id, 0), regla.secundaria(f)))

    for i, fila in enumerate(ordenadas):
        fila['posicion'] = i + 1
        # Empate total con un vecino: lo resuelve una persona (por ejemplo, por sorteo).
        fila['empate_pendiente'] = (i > 0 and claves[i] == claves[i - 1]) or (
            i + 1 < len(claves) and claves[i] == claves[i + 1]
        )
    return ordenadas


def _puntos_directos(grupo, jugados, regla):
    """Puntos que cada equipo del grupo sumó en los partidos jugados solo entre ellos."""
    ids = {f['equipo'].id for f in grupo}
    puntos = dict.fromkeys(ids, 0)
    for p in jugados:
        if p.equipo_a_id in ids and p.equipo_b_id in ids:
            lado_a, lado_b = regla.lados(p.detalle)
            puntos[p.equipo_a_id] += lado_a['pts']
            puntos[p.equipo_b_id] += lado_b['pts']
    return puntos
