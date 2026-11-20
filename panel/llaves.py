"""Las llaves de la eliminatoria para el celular (Competición), una fase a la vez al estilo de las de la FIFA: botones de fase arriba
(Semifinal, Final) y, debajo, solo los cruces de la fase elegida; en «Final» va la final y, debajo, el tercer puesto.

Se arma con los partidos reales de cada fase, sin calcular quién clasifica (eso lo hace `frontend/lib/competicion/llaves.ts` para el Livescore):
un cruce sin equipos dice «Por definir» y a la final y al tercer puesto, mientras esperan, «Ganador / Perdedor semifinal N» (o el
equipo, si esa semifinal ya terminó)."""

from .templatetags.panel_extras import marcador

ESPERA = 'Por definir'


def _orden(p):
    return (p.fecha_hora, p.id)


def _rival_de(p, equipo):
    return p.equipo_b if p.equipo_a_id == equipo.id else p.equipo_a


def _ganador(p):
    """El equipo que ganó un partido ya decidido (o None)."""
    if p.ganador_id and p.estado == 'finalizado':
        return p.equipo_a if p.equipo_a_id == p.ganador_id else p.equipo_b
    return None


def _perdedor(p):
    ganador = _ganador(p)
    return _rival_de(p, ganador) if ganador else None


def _cruce(p, etiqueta, mias, esperas=(ESPERA, ESPERA), reemplazos=(None, None)):
    """Un cruce: su etiqueta (solo las semifinales la llevan: el título de arriba ya dice cuál es), el estado o la hora y los dos lados
    con el tanteo de cada uno. `reemplazos` llena el lugar de un equipo que el partido aún no tiene con el de la semifinal ya terminada.
    `campeon` es quien ganó el partido, para la banda de la final."""
    m = marcador(p)
    lados = []
    for equipo, reemplazo, espera, tanteo in zip((p.equipo_a, p.equipo_b), reemplazos, esperas, (m['a'], m['b'])):
        equipo = equipo or reemplazo
        lados.append({
            'equipo': equipo, 'espera': espera, 'tanteo': tanteo,
            'gana': bool(equipo) and p.ganador_id == equipo.id,
            'perdio': bool(equipo) and bool(p.ganador_id) and p.ganador_id != equipo.id,
            'mia': bool(equipo) and equipo.id in mias,
        })
    return {'partido': p, 'etiqueta': etiqueta, 'lados': lados, 'wo': m['texto'] == 'W.O.', 'campeon': _ganador(p)}


def construir_llave(partidos, mias=()):
    """`partidos`: los de las fases de eliminatoria de una categoría. Devuelve None si no hay ninguno; si no, `fases` (cada una con sus
    `bloques`: un título y sus cruces, y si es el de la final) y `activa`, la clave de la fase que se abre: la primera con algo por jugar
    o, si todo terminó, la última."""
    nombre = lambda p: p.fase_grupo.nombre.lower()  # noqa: E731
    semis = sorted((p for p in partidos if 'semi' in nombre(p)), key=_orden)
    terceros = sorted((p for p in partidos if 'tercer' in nombre(p)), key=_orden)
    finales = sorted((p for p in partidos if 'final' in nombre(p) and 'semi' not in nombre(p) and 'tercer' not in nombre(p)), key=_orden)
    if not (semis or terceros or finales):
        return None
    dos_semis = len(semis) == 2

    fases = []
    if semis:
        cruces = [_cruce(p, f'Semifinal {n}' if len(semis) > 1 else 'Semifinal', mias) for n, p in enumerate(semis, 1)]
        fases.append({'clave': 'semifinal', 'nombre': 'Semifinal', 'partidos': semis, 'bloques': [{'titulo': '', 'cruces': cruces, 'final': False}]})
    bloques, de_la_fase = [], []
    if finales:
        esperas = ('Ganador semifinal 1', 'Ganador semifinal 2') if dos_semis else (ESPERA, ESPERA)
        ganadores = tuple(_ganador(p) for p in semis) if dos_semis else (None, None)
        bloques.append({'titulo': 'Final', 'cruces': [_cruce(finales[0], '', mias, esperas, ganadores)], 'final': True})
        de_la_fase.append(finales[0])
    if terceros:
        esperas = ('Perdedor semifinal 1', 'Perdedor semifinal 2') if dos_semis else (ESPERA, ESPERA)
        perdedores = tuple(_perdedor(p) for p in semis) if dos_semis else (None, None)
        bloques.append({'titulo': 'Tercer puesto', 'cruces': [_cruce(terceros[0], '', mias, esperas, perdedores)], 'final': False})
        de_la_fase.append(terceros[0])
    if bloques:
        fases.append({'clave': 'final', 'nombre': 'Final', 'partidos': de_la_fase, 'bloques': bloques})

    activa = next((f['clave'] for f in fases if any(p.estado != 'finalizado' for p in f['partidos'])), fases[-1]['clave'])
    return {'fases': fases, 'activa': activa}
