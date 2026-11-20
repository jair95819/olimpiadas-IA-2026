"""Consultas y armados que comparten las pantallas de la Mesa, del capitán y de la Competición."""

from collections import Counter

from torneo.models import CambioEnviado, FaseGrupo, Partido, VerificacionAlineacion

PARTIDOS = Partido.objects.select_related(
    'fase_grupo__disciplina', 'equipo_a__pais', 'equipo_a__ciclo', 'equipo_b__pais', 'equipo_b__ciclo',
)


def por_estado(partidos):
    """En vivo, próximos (lo más cercano primero) y finalizados (lo más reciente primero)."""
    partidos = list(partidos)
    return {
        'en_vivo': [p for p in partidos if p.estado == Partido.Estado.EN_VIVO],
        'proximos': [p for p in partidos if p.estado == Partido.Estado.PROGRAMADO],
        'finalizados': [p for p in reversed(partidos) if p.estado == Partido.Estado.FINALIZADO],
    }


# --- Mesa de Control: lista de partidos -----------------------------------

def orden_fase(fase):
    """Grupos primero, luego semifinal, tercer puesto y final (como el Livescore)."""
    nombre = fase.nombre.lower()
    if fase.tipo == FaseGrupo.Tipo.GRUPO:
        return 0
    if 'semi' in nombre:
        return 1
    if 'tercer' in nombre:
        return 2
    return 3 if 'final' in nombre else 4


def categorias():
    """Las competiciones del torneo (deporte y categoría), que salen de sus fases."""
    fases = FaseGrupo.objects.select_related('disciplina').order_by('disciplina__nombre', 'genero')
    vistas, lista = set(), []
    for f in fases:
        if (f.disciplina_id, f.genero) not in vistas:
            vistas.add((f.disciplina_id, f.genero))
            lista.append({
                'disciplina': f.disciplina_id, 'genero': f.genero,
                'nombre': f'{f.disciplina.nombre} {f.get_genero_display().lower()}',
            })
    return lista


def con_avisos(partidos):
    """A cada partido le cuelga cuántas alineaciones tiene validadas y cuántos cambios esperan a la Mesa."""
    partidos = list(partidos)
    ids = [p.id for p in partidos]
    verificadas = Counter(VerificacionAlineacion.objects.filter(partido_id__in=ids).values_list('partido_id', flat=True))
    pendientes = Counter(
        CambioEnviado.objects.filter(partido_id__in=ids, estado=CambioEnviado.Estado.PENDIENTE).values_list('partido_id', flat=True)
    )
    for p in partidos:
        p.verificadas = verificadas[p.id]
        p.cambios_pendientes = pendientes[p.id]
    return partidos


def a_validar_primero(partido):
    """Orden de «Próximos»: primero los que ya tienen sus dos equipos (se pueden validar), por hora; los «por definir» al final."""
    return (not partido.tiene_equipos, partido.fecha_hora)
