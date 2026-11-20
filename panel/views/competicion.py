"""La Competición (solo lectura): la del capitán, la de la Mesa y el detalle de cualquier partido para el capitán. El armado está en `panel/competicion.py`."""




from django.db.models import Q
from django.shortcuts import get_object_or_404, render

from torneo.models import Equipo

from .. import roles
from ..competicion import contexto_competicion
from ..consultas import PARTIDOS
from ..presentacion import contexto_gestion
from ..roles import rol_requerido
from .capitan import equipos_del_capitan


# --- La competición (solo lectura) ----------------------------------------

@rol_requerido(roles.CAPITAN)
def partido_competicion(request, pk):
    """El detalle de cualquier partido de la competición, solo lectura: para ver cómo le fue a los rivales."""
    p = get_object_or_404(PARTIDOS, pk=pk)
    mio = Equipo.objects.filter(capitanes__usuario=request.user).filter(Q(partidos_como_a=p) | Q(partidos_como_b=p)).first()
    contexto = {'partido': p, 'mio': mio, 'solo_lectura': True, 'lados': [], 'tabla_sets': []}
    if p.tiene_equipos:
        contexto.update(contexto_gestion(p))
    return render(request, 'panel/capitan_ver_partido.html', contexto)


@rol_requerido(roles.CAPITAN)
def competicion_capitan(request):
    """Partidos, fase de grupos y eliminatoria de cada categoría; se abre la de su equipo y se resaltan los suyos."""
    equipos = equipos_del_capitan(request)
    contexto = contexto_competicion(
        request, 'panel:competicion_partido',
        suyas={(e.disciplina_id, e.genero) for e in equipos}, mias={e.id for e in equipos},
    )
    return render(request, 'panel/competicion.html', contexto)


@rol_requerido(roles.MESA)
def competicion_mesa(request):
    """Cómo va el evento, para la Mesa de Control: toda la competición, y cada partido lleva a su gestión."""
    return render(request, 'panel/competicion.html', contexto_competicion(request, 'panel:partido'))
