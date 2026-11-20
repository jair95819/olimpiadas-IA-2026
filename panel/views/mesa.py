"""La Mesa de Control: la lista de partidos con sus filtros y el buzón de cambios que envían los capitanes."""

from django.shortcuts import render

from torneo.models import CambioEnviado

from .. import roles
from ..consultas import PARTIDOS, a_validar_primero, categorias, con_avisos, por_estado
from ..roles import rol_requerido


ESTADOS_MESA = [('', 'Todos'), ('en_vivo', 'En vivo'), ('proximos', 'Próximos encuentros'), ('finalizados', 'Finalizados')]


def _enlace_filtro(request, **cambios):
    """La misma página con otro filtro; los demás (deporte, estado, fase) se conservan."""
    params = request.GET.copy()
    for clave, valor in cambios.items():
        if valor:
            params[clave] = valor
        else:
            params.pop(clave, None)
    q = params.urlencode()
    return f'{request.path}?{q}' if q else request.path


@rol_requerido(roles.MESA)
def mesa(request):
    """Partidos de la Mesa: En vivo, Próximos (los más cercanos, para validar a sus jugadores) y Finalizados.
    Filtros: deporte (sin categoría, todos) y estado (un desplegable). Dentro de cada lista, por hora."""
    todas = categorias()
    elegida = next(
        (c for c in todas if str(c['disciplina']) == request.GET.get('disciplina') and c['genero'] == request.GET.get('genero')), None,
    )
    estado = request.GET.get('estado') if request.GET.get('estado') in dict(ESTADOS_MESA) else ''

    partidos = PARTIDOS.order_by('fecha_hora', 'id')
    if elegida:
        partidos = partidos.filter(fase_grupo__disciplina_id=elegida['disciplina'], fase_grupo__genero=elegida['genero'])
    # Cancha: la sede de cada partido (solo las que tienen partidos, para que el filtro no ofrezca canchas vacías).
    canchas = sorted({p.sede for p in partidos if p.sede})
    sede = request.GET.get('sede') if request.GET.get('sede') in canchas else ''
    if sede:
        partidos = partidos.filter(sede=sede)
    partidos = con_avisos(partidos)
    estados = por_estado(partidos)
    ver = {'en_vivo': estado in ('', 'en_vivo'), 'proximos': estado in ('', 'proximos'), 'finalizados': estado in ('', 'finalizados')}
    en_vivo = estados['en_vivo'] if ver['en_vivo'] else []
    proximos = sorted(estados['proximos'], key=a_validar_primero) if ver['proximos'] else []
    finalizados = estados['finalizados'] if ver['finalizados'] else []
    return render(request, 'panel/mesa.html', {
        'categorias': todas, 'elegida': elegida, 'todos': elegida is None, 'hay_partidos': bool(en_vivo or proximos or finalizados),
        'filtrado': bool(estado),
        'estado_nombre': dict(ESTADOS_MESA)[estado] if estado else 'Filtrar por estado',
        'sede_nombre': sede or 'Todas las canchas',
        'filtros_activos': bool(sede) + bool(estado),  # los dos que se esconden tras el ícono de filtros del celular
        'opciones_sede': [{'nombre': 'Todas las canchas', 'url': _enlace_filtro(request, sede=''), 'activa': not sede}]
        + [{'nombre': c, 'url': _enlace_filtro(request, sede=c), 'activa': c == sede} for c in canchas],
        'ver': ver,
        'en_vivo': en_vivo,
        'proximos': proximos,
        'finalizados': finalizados,
        'opciones_estado': [{'nombre': n, 'url': _enlace_filtro(request, estado=c), 'activa': c == estado} for c, n in ESTADOS_MESA],
    })


# --- Mesa de Control: avisos ----------------------------------------------

@rol_requerido(roles.MESA)
def cambios(request):
    """Los cambios que enviaron los capitanes: los pendientes para registrar y los últimos ya atendidos."""
    base = CambioEnviado.objects.select_related(
        'partido__fase_grupo__disciplina', 'partido__equipo_a__pais', 'partido__equipo_b__pais', 'equipo__pais', 'sale', 'entra',
    )
    pendientes = list(base.filter(estado=CambioEnviado.Estado.PENDIENTE))
    return render(request, 'panel/cambios.html', {
        'pendientes': pendientes,
        'atendidos': base.exclude(estado=CambioEnviado.Estado.PENDIENTE).order_by('-enviado_en')[:15],
    })
