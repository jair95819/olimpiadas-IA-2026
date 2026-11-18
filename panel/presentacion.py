"""Lo que las pantallas de la Mesa necesitan de un partido, ya armado (mismo cruce incidencia-jugador que el Livescore:
`frontend/lib/alineacion.ts`)."""

from torneo import detalle as dj
from torneo.gestion import set_en_juego, token_de, ultimo_minuto
from torneo.models import CambioEnviado

ETIQUETAS = {
    'GOL': 'Gol', 'AUTOGOL': 'Autogol', 'PENAL': 'Gol de penal', 'AMARILLA': 'Tarjeta amarilla', 'ROJA': 'Tarjeta roja',
    'CAMBIO': 'Cambio', 'EXPULSION': 'Expulsión', 'DESCALIFICACION': 'Descalificación', 'TIEMPO': 'Tiempo muerto',
}

# Botones de incidencia de cada deporte (el tiempo muerto de vóley y los puntos van aparte: no piden datos).
BOTONES = {
    'futbol': [('GOL', 'Gol'), ('PENAL', 'Gol de penal'), ('AUTOGOL', 'Autogol'), ('AMARILLA', 'Amarilla'), ('ROJA', 'Roja'), ('CAMBIO', 'Cambio')],
    'voley': [('AMARILLA', 'Amarilla'), ('ROJA', 'Roja'), ('EXPULSION', 'Expulsión'), ('DESCALIFICACION', 'Descalificación'), ('CAMBIO', 'Cambio')],
}


def cuando(i):
    """En la lista de incidencias: «14'» en fútbol; en vóley, el set y el marcador de ese set en ese momento."""
    if 'set' in i:
        return {'principal': f'Set {i["set"]}', 'detalle': f'{i["puntos_a"]}-{i["puntos_b"]}'}
    return {'principal': f'{i["minuto"]}\'', 'detalle': ''}


def cuando_corto(i):
    """Junto a un jugador: «14'» en fútbol, «S2» en vóley."""
    return f'S{i["set"]}' if 'set' in i else f'{i["minuto"]}\''


def marcas_por_jugador(incidencias):
    """{id de jugador: [{tipo, papel, corto}]} en orden. Las anónimas no cuentan; un cambio cuenta para los dos."""
    marcas = {}

    def anotar(id_, tipo, papel, corto):
        if id_ is not None:
            marcas.setdefault(id_, []).append({'tipo': tipo, 'papel': papel, 'corto': corto})

    for i in incidencias:
        anotar(i.get('jugador'), i['tipo'], 'sale' if i['tipo'] == 'CAMBIO' else '', cuando_corto(i))
        anotar(i.get('entra'), i['tipo'], 'entra', cuando_corto(i))
    return marcas


def contexto_gestion(partido):
    """Todo lo que pinta la pantalla de gestión de un partido con sus dos equipos."""
    d = partido.detalle
    walkover = dj.es_walkover(d)
    incidencias = [] if walkover else d['incidencias']
    marcas = marcas_por_jugador(incidencias)
    convocados = list(partido.alineacion.select_related('jugador'))
    verificaciones = {v.equipo_id: v for v in partido.verificaciones.select_related('verificada_por')}
    por_id = {a.jugador_id: a.jugador for a in convocados}

    lados = []
    for lado, equipo in (('A', partido.equipo_a), ('B', partido.equipo_b)):
        suyos = [a for a in convocados if a.jugador.equipo_id == equipo.id]
        fila = lambda a: {'jugador': a.jugador, 'marcas': marcas.get(a.jugador_id, [])}  # noqa: E731
        lados.append({
            'lado': lado,
            'equipo': equipo,
            'titulares': [fila(a) for a in suyos if a.titular],
            'suplentes': [fila(a) for a in suyos if not a.titular],
            'jugadores': [a.jugador for a in suyos],
            'verificacion': verificaciones.get(equipo.id),
        })

    filas = []
    for n, i in enumerate(incidencias):
        lado = lados[0] if i['equipo'] == 'A' else lados[1]
        filas.append({
            'token': token_de(i, n), 'tipo': i['tipo'], 'etiqueta': ETIQUETAS[i['tipo']], 'equipo': lado['equipo'],
            'cuando': cuando(i), 'jugador': por_id.get(i.get('jugador')), 'entra': por_id.get(i.get('entra')),
            'asistente': por_id.get(i.get('asistencia')),
        })

    voley = partido.tipo_deporte == 'voley'
    en_juego = set_en_juego(d, partido.fase_grupo.tipo) if voley and not walkover else None
    empate = (not walkover and not voley and d['goles_a'] == d['goles_b'])
    return {
        'partido': partido,
        'walkover': walkover,
        'lados': lados,
        'incidencias': filas,
        'botones': BOTONES[partido.tipo_deporte],
        'parciales': [] if walkover or not voley else d['parciales'],
        'set_en_juego': en_juego,
        'minuto_inicial': 0 if walkover or voley else ultimo_minuto(d),
        'necesita_desempate': empate and partido.fase_grupo.tipo == 'eliminatoria',
        'sin_validar': [l['equipo'] for l in lados if not l['verificacion']],
        'todo_validado': all(l['verificacion'] for l in lados),
        'cambios': partido.cambios_enviados.filter(estado=CambioEnviado.Estado.PENDIENTE).select_related('equipo__pais', 'sale', 'entra'),
    }


def contexto_validacion(partido):
    """Para la pantalla de validación: por equipo, quiénes están validados y quiénes faltan, y los últimos escaneos."""
    convocados = list(partido.alineacion.select_related('jugador', 'validado_por'))
    verificaciones = {v.equipo_id: v for v in partido.verificaciones.select_related('verificada_por')}
    lados = []
    for lado, equipo in (('A', partido.equipo_a), ('B', partido.equipo_b)):
        suyos = sorted(
            (a for a in convocados if a.jugador.equipo_id == equipo.id),
            key=lambda a: (not a.titular, a.jugador.dorsal or 999, a.jugador.nombre),
        )
        filas = [
            {
                'alineacion': a, 'jugador': a.jugador, 'validado': a.validado,
                'sin_id': not (a.jugador.dni or a.jugador.codigo), 'inhabilitado': not a.jugador.habilitado,
            }
            for a in suyos
        ]
        validados = sum(1 for f in filas if f['validado'])
        lados.append({
            'lado': lado, 'equipo': equipo, 'filas': filas, 'total': len(filas), 'validados': validados, 'pendientes': len(filas) - validados,
            'porcentaje': round(100 * validados / len(filas)) if filas else 0,
            'verificacion': verificaciones.get(equipo.id),
            'sin_id': sum(1 for f in filas if f['sin_id']),
        })
    ultimos = sorted((a for a in convocados if a.validado), key=lambda a: a.validado_en, reverse=True)[:6]
    return {'partido': partido, 'lados': lados, 'ultimos': ultimos, 'todo_validado': all(l['verificacion'] for l in lados)}
