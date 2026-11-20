"""Inhabilitados: los jugadores que no se pueden convocar (por su capitán y por la Mesa o el árbitro) y cómo la Mesa añade y retira inhabilitaciones."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from torneo.models import Equipo, Jugador, MotivoInhabilitacion

from .. import roles
from ..roles import rol_requerido


@rol_requerido(roles.MESA)
def inhabilitados(request):
    """Los jugadores que no se pueden convocar, en dos secciones: los que su capitán marcó (lesión) y los que la Mesa o el árbitro dejaron fuera
    (con su motivo, hasta que se retiren). Desde aquí la Mesa añade y retira inhabilitaciones."""
    base = Jugador.objects.select_related('equipo__pais', 'equipo__ciclo', 'equipo__disciplina').order_by(
        'equipo__disciplina__nombre', 'equipo__genero', 'equipo__pais__nombre', 'dorsal',
    )
    # El formulario de «Añadir inhabilitación»: país → equipo → jugador. País y equipo ofrecen siempre todos los que hay (aunque un equipo aún no tenga
    # jugadores registrados); los jugadores llegan agrupados por equipo (los que ya están inhabilitados por la Mesa no se ofrecen) y panel.js filtra
    # por el país y el equipo elegidos; sin JS se elige el jugador de la lista agrupada.
    equipos = list(
        Equipo.objects.select_related('pais', 'ciclo', 'disciplina').prefetch_related('jugadores').order_by(
            'pais__nombre', 'disciplina__nombre', 'genero',
        )
    )
    grupos = [{'equipo': e, 'jugadores': [j for j in e.jugadores.all() if not j.inhabilitado_por_mesa]} for e in equipos]
    grupos = [g for g in grupos if g['jugadores']]
    paises = sorted({(e.pais_id, e.pais.nombre) for e in equipos}, key=lambda par: par[1])
    return render(request, 'panel/inhabilitados.html', {
        'por_capitan': base.filter(habilitado=False),
        'por_mesa': base.filter(inhabilitado_por_mesa=True),
        'equipos': equipos, 'grupos': grupos, 'paises': paises, 'motivos': MotivoInhabilitacion.choices,
    })


@rol_requerido(roles.MESA)
@require_POST
def inhabilitacion_agregar(request):
    """La Mesa deja fuera a un jugador por un motivo. Su capitán lo ve como «Jugador inhabilitado por la Mesa»."""
    pk = request.POST.get('jugador', '')
    jugador = Jugador.objects.select_related('equipo__pais').filter(pk=pk).first() if pk.isdigit() else None
    if jugador is None:
        messages.error(request, 'Elige el jugador que se va a inhabilitar.')
        return redirect('panel:inhabilitados')
    try:
        jugador.inhabilitar_por_mesa(request.POST.get('motivo', ''))
    except ValidationError as e:
        messages.error(request, ' '.join(e.messages))
    else:
        messages.success(
            request,
            f'{jugador.nombre} ({jugador.equipo.pais}) quedó inhabilitado por la Mesa: {jugador.get_motivo_inhabilitacion_display().lower()}. '
            'Su capitán lo verá en su equipo.',
        )
    return redirect('panel:inhabilitados')


@rol_requerido(roles.MESA)
@require_POST
def inhabilitacion_retirar(request, pk):
    """La inhabilitación terminó: el jugador vuelve a poder convocarse."""
    jugador = get_object_or_404(Jugador.objects.select_related('equipo__pais'), pk=pk)
    try:
        jugador.retirar_inhabilitacion()
    except ValidationError as e:
        messages.error(request, ' '.join(e.messages))
    else:
        messages.success(request, f'Se retiró la inhabilitación de {jugador.nombre} ({jugador.equipo.pais}).')
    return redirect('panel:inhabilitados')
