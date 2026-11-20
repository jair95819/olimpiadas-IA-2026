"""Lo que las pantallas de la Mesa necesitan de un partido, ya armado (mismo cruce incidencia-jugador que el Livescore:
`frontend/lib/partido/alineacion.ts`)."""

from torneo import detalle as dj
from torneo.gestion import cancha_y_banca, set_en_juego, token_de
from torneo.reloj import hitos as reloj_hitos
from torneo.reloj import periodo as reloj_periodo
from torneo.reloj import texto_de
from torneo.models import CambioEnviado
from torneo.reglas import SETS_MAXIMOS

ETIQUETAS = {
    'GOL': 'Gol', 'AUTOGOL': 'Autogol', 'PENAL': 'Gol de penal', 'PENAL_SANCIONADO': 'Penal', 'AMARILLA': 'Tarjeta amarilla',
    'ROJA': 'Tarjeta roja', 'CAMBIO': 'Cambio', 'EXPULSION': 'Expulsión', 'DESCALIFICACION': 'Descalificación',
    'TIEMPO': 'Tiempo muerto', 'ANULACION': 'Anulación',
}
# Lo que dice la incidencia nueva al anular cada acción de fútbol.
ETIQUETAS_ANULADA = {
    'GOL': 'Gol anulado', 'AUTOGOL': 'Autogol anulado', 'PENAL': 'Gol de penal anulado', 'PENAL_SANCIONADO': 'Penal anulado',
    'AMARILLA': 'Tarjeta amarilla anulada', 'ROJA': 'Tarjeta roja anulada', 'CAMBIO': 'Cambio anulado',
}

# Botones de incidencia de cada deporte (el tiempo muerto de vóley y los puntos van aparte: no piden datos).
BOTONES = {
    'futbol': [
        ('GOL', 'Gol'), ('PENAL', 'Gol de penal'), ('PENAL_SANCIONADO', 'Penal'), ('AUTOGOL', 'Autogol'),
        ('AMARILLA', 'Amarilla'), ('ROJA', 'Roja'), ('CAMBIO', 'Cambio'),
    ],
    'voley': [('AMARILLA', 'Amarilla'), ('ROJA', 'Roja'), ('EXPULSION', 'Expulsión'), ('DESCALIFICACION', 'Descalificación'), ('CAMBIO', 'Cambio')],
}


def cuando(i):
    """En la lista de incidencias: «14'» o «15+2'» en fútbol; en vóley, el set y el marcador de ese set en ese momento."""
    if 'set' in i:
        return {'principal': f'Set {i["set"]}', 'detalle': f'{i["puntos_a"]}-{i["puntos_b"]}'}
    return {'principal': texto_de(i['minuto'], i.get('adicional', 0)), 'detalle': ''}


def cuando_corto(i):
    """Junto a un jugador: «14'» en fútbol, «S2» en vóley."""
    return f'S{i["set"]}' if 'set' in i else texto_de(i['minuto'], i.get('adicional', 0))


def marcas_por_jugador(incidencias):
    """{id de jugador: [{tipo, papel, corto}]} en orden. Las anónimas no cuentan; un cambio cuenta para los dos. Las anuladas
    (y las anulaciones, que solo las documentan) no cuentan."""
    marcas = {}

    def anotar(id_, tipo, papel, corto):
        if id_ is not None:
            marcas.setdefault(id_, []).append({'tipo': tipo, 'papel': papel, 'corto': corto})

    for i in incidencias:
        if i.get('anulada') or i['tipo'] == 'ANULACION':
            continue
        anotar(i.get('jugador'), i['tipo'], 'sale' if i['tipo'] == 'CAMBIO' else '', cuando_corto(i))
        anotar(i.get('entra'), i['tipo'], 'entra', cuando_corto(i))
    return marcas


def tabla_de_sets(detalle, estado):
    """Los puntos por set de un partido de vóley, siempre con los 3 sets: [{set, a, b, actual, ganador}]. Un set que aún no se
    juega no tiene puntos (None); `ganador` ('A' o 'B') solo en los sets ya terminados."""
    por_set = {p['set']: p for p in detalle['parciales']}
    actual = detalle['set_actual']
    filas = []
    for n in range(1, SETS_MAXIMOS + 1):
        parcial = por_set.get(n)
        terminado = parcial is not None and (n < actual or estado == 'finalizado')
        a, b = (parcial['puntos_a'], parcial['puntos_b']) if parcial else (None, None)
        filas.append({
            'set': n, 'a': a, 'b': b, 'actual': estado == 'en_vivo' and n == actual,
            'ganador': ('A' if a > b else 'B' if b > a else None) if terminado else None,
        })
    return filas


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
        cancha, banca = cancha_y_banca(partido, equipo) if partido.estado == 'en_vivo' and not walkover else ([], [])
        fila = lambda a: {'jugador': a.jugador, 'marcas': marcas.get(a.jugador_id, [])}  # noqa: E731
        lados.append({
            'lado': lado,
            'equipo': equipo,
            'titulares': [fila(a) for a in suyos if a.titular],
            'suplentes': [fila(a) for a in suyos if not a.titular],
            'jugadores': [a.jugador for a in suyos],
            # Para el cuadro de Cambio: sale quien está en la cancha y entra un suplente disponible.
            'en_cancha': {j.id for j in cancha},
            'banca': banca,
            'verificacion': verificaciones.get(equipo.id),
        })

    futbol = partido.tipo_deporte == 'futbol'
    filas = []
    for n, i in enumerate(incidencias):
        lado = lados[0] if i['equipo'] == 'A' else lados[1]
        anulacion = i['tipo'] == 'ANULACION'
        filas.append({
            'token': token_de(i, n), 'tipo': i['tipo'], 'equipo': lado['equipo'],
            'etiqueta': ETIQUETAS_ANULADA[i['anula']] if anulacion else ETIQUETAS[i['tipo']],
            'cuando': cuando(i), 'jugador': por_id.get(i.get('jugador')), 'entra': por_id.get(i.get('entra')),
            'asistente': por_id.get(i.get('asistencia')),
            'anulada': bool(i.get('anulada')), 'razon': dj.RAZONES_ANULACION.get(i.get('razon'), ''),
            # En fútbol una incidencia no se borra: se anula (con una razón de estas, según lo que sea).
            'anulable': futbol and not anulacion and not i.get('anulada'),
            'razones': ' '.join(dj.RAZONES_DE.get(i['tipo'], ())),
            'orden': (i.get('minuto', 0), i.get('adicional', 0), 0),
        })
    # El reloj va marcando el inicio y el fin de cada tiempo entre las incidencias.
    marcas_reloj = None if walkover or not futbol else d.get('reloj')
    if marcas_reloj:
        filas = sorted(filas + [
            {'hito': True, 'tipo': h['clave'], 'etiqueta': h['etiqueta'], 'cuando': {'principal': h['texto'], 'detalle': ''},
             'orden': (h['minuto'], h['adicional'], h['peso'])}
            for h in reloj_hitos(marcas_reloj)
        ], key=lambda f: f['orden'])

    voley = partido.tipo_deporte == 'voley'
    en_juego = set_en_juego(d, partido.fase_grupo.tipo) if voley and not walkover else None
    empate = (not walkover and not voley and d['goles_a'] == d['goles_b'])
    return {
        'partido': partido,
        'walkover': walkover,
        # Tiempo adicional que anunció el árbitro: [(1, minutos), (2, minutos)]; el tiempo en que se anota es el que está en juego.
        'adicionales': [(1, marcas_reloj['adicional_1t']), (2, marcas_reloj['adicional_2t'])] if marcas_reloj else [],
        'tiempo_actual': 2 if marcas_reloj and reloj_periodo(marcas_reloj) in ('segundo_tiempo', 'terminado') else 1,
        'lados': lados,
        'incidencias': filas,
        'razones': dj.RAZONES_ANULACION.items(),  # para el cuadro de anular
        'botones': BOTONES[partido.tipo_deporte],
        'tabla_sets': tabla_de_sets(d, partido.estado) if voley and not walkover and partido.estado != 'programado' else [],
        'set_en_juego': en_juego,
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
                'sin_id': not (a.jugador.dni or a.jugador.codigo), 'inhabilitado': not a.jugador.disponible, 'por_mesa': a.jugador.inhabilitado_por_mesa,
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
