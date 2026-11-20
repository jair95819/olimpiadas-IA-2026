"""Quién está en la cancha y quién en la banca, según la alineación y los cambios ya registrados."""

from .. import detalle as dj


def cancha_y_banca(partido, equipo):
    """(en la cancha, en la banca): jugadores convocados de `equipo`, según los cambios ya registrados.

    Cancha = titulares, menos los que salieron y más los que entraron. Banca = el resto de convocados; en fútbol, quien
    ya salió no vuelve a entrar (en vóley sí). Sirve para ofrecer solo opciones sensatas al enviar un cambio.
    """
    convocados = list(partido.alineacion.filter(jugador__equipo=equipo).select_related('jugador'))
    por_id = {a.jugador_id: a.jugador for a in convocados}
    cancha = {a.jugador_id for a in convocados if a.titular}
    salieron = set()
    if not dj.es_walkover(partido.detalle):
        lado = 'A' if equipo.id == partido.equipo_a_id else 'B'
        for i in partido.detalle.get('incidencias', ()):
            if i['equipo'] == lado and i['tipo'] == 'CAMBIO' and not i.get('anulada'):
                cancha.discard(i['jugador'])
                cancha.add(i['entra'])
                salieron.add(i['jugador'])
    voley = partido.tipo_deporte == 'voley'
    return (
        [por_id[i] for i in sorted(cancha, key=lambda i: (por_id[i].dorsal or 999, por_id[i].nombre)) if i in por_id],
        [a.jugador for a in convocados if a.jugador_id not in cancha and (voley or a.jugador_id not in salieron)],
    )
