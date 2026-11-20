"""La gestión de un partido por la Mesa: botones de juego (un solo endpoint), validación por escaneo, marcador y alineación."""

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from torneo import gestion
from torneo.alineacion import AlineacionForm
from torneo.marcador import Marcador
from torneo.models import Jugador

from .. import roles
from ..consultas import PARTIDOS
from ..destinos import siguiente
from ..presentacion import ETIQUETAS, ETIQUETAS_ANULADA, contexto_gestion, contexto_validacion
from ..roles import rol_requerido


# --- Mesa de Control: un partido ------------------------------------------

def _partido_con_equipos(request, pk):
    """El partido, o None si todavía no tiene sus dos equipos (entonces ya avisó y hay que volver a la Mesa)."""
    partido = get_object_or_404(PARTIDOS, pk=pk)
    if partido.tiene_equipos:
        return partido
    messages.error(request, 'Define los dos equipos del partido antes de gestionarlo.')
    return None


@rol_requerido(roles.MESA)
def partido(request, pk):
    p = _partido_con_equipos(request, pk)
    if p is None:
        return redirect('panel:mesa')
    return render(request, 'panel/partido.html', contexto_gestion(p))


def _entero(valor, nombre, obligatorio=False):
    if valor in (None, ''):
        if obligatorio:
            raise ValidationError(f'Falta «{nombre}».')
        return None
    try:
        return int(valor)
    except ValueError:
        raise ValidationError(f'«{nombre}» no es válido.')


def _equipo_del_lado(partido, lado):
    if lado not in ('A', 'B'):
        raise ValidationError('Elige el equipo.')
    return partido.equipo_a if lado == 'A' else partido.equipo_b


def _a_iniciar(request, partido):
    """Un partido empieza con las dos alineaciones validadas; si faltan, la Mesa puede iniciarlo igual (`forzar`)."""
    if request.POST.get('forzar') != '1':
        validadas = set(partido.verificaciones.values_list('equipo_id', flat=True))
        faltan = [e.pais.nombre for e in (partido.equipo_a, partido.equipo_b) if e.id not in validadas]
        if faltan:
            raise ValidationError(
                f'Falta validar la alineación de {" y ".join(faltan)}: escanea a sus jugadores en «Validación», o inicia el partido de todos modos.'
            )
    gestion.iniciar(partido)
    return 'Partido iniciado.'


def _a_finalizar(request, partido):
    gestion.finalizar(partido, request.POST.get('desempate'))
    return 'Partido finalizado.'


def _a_reabrir(request, partido):
    gestion.reabrir(partido)
    return 'Partido reabierto.'


def _a_primer_tiempo(request, partido):
    gestion.finalizar_primer_tiempo(partido)
    return 'Primer tiempo finalizado.'


def _a_segundo_tiempo(request, partido):
    gestion.iniciar_segundo_tiempo(partido)
    return 'Segundo tiempo iniciado.'


def _a_adicional(request, partido):
    delta = -1 if request.POST.get('delta') == '-1' else 1
    tiempo = _entero(request.POST.get('tiempo'), 'tiempo', True)
    gestion.tiempo_adicional(partido, tiempo, delta)
    return f'Tiempo adicional del {tiempo}.º tiempo: +{partido.detalle["reloj"][f"adicional_{tiempo}t"]} min.'


def _a_incidencia(request, partido):
    p = request.POST
    tipo = p.get('tipo')
    gestion.agregar_incidencia(
        partido, p.get('lado'), tipo,
        jugador=_entero(p.get('jugador'), 'jugador'), entra=_entero(p.get('entra'), 'entra'),
        asistencia=_entero(p.get('asistencia'), 'asistencia'),  # el minuto sale del reloj del partido
    )
    return f'Registrado: {ETIQUETAS.get(tipo, "incidencia").lower()}.' + _aviso_de_sanciones(partido)


def _aviso_de_sanciones(partido):
    """Si la incidencia fue una tarjeta roja, el jugador quedó inhabilitado por la Mesa: se dice, porque hay que retirarlo a mano al cumplir la sanción."""
    nombres = ', '.join(f'{j.nombre} ({j.equipo.pais})' for j in getattr(partido, 'sanciones_aplicadas', ()))
    return f' {nombres} quedó inhabilitado por la Mesa (tarjeta roja): retira la sanción en Inhabilitados cuando la cumpla.' if nombres else ''


def _a_quitar(request, partido):
    gestion.quitar_incidencia(partido, request.POST.get('token', ''))  # vóley: en fútbol se anula
    return 'Incidencia quitada.'


def _a_anular(request, partido):
    token = request.POST.get('token', '')
    anulacion = gestion.anular_incidencia(partido, token, request.POST.get('razon') or None)
    return f'{ETIQUETAS_ANULADA[anulacion["anula"]]}.'


def _a_punto(request, partido):
    delta = -1 if request.POST.get('delta') == '-1' else 1
    gestion.punto_voley(partido, request.POST.get('lado'), delta)
    return 'Punto quitado.' if delta < 0 else 'Punto anotado.'


def _a_escanear(request, partido):
    """Valida al jugador del código leído (DNI o código de estudiante)."""
    r = gestion.escanear(partido, request.POST.get('codigo', ''), request.user)
    quien = f'{r.jugador.nombre} ({r.equipo.pais}, n.º {r.jugador.dorsal or "–"})'
    if r.ya:
        return f'{quien} ya estaba validado.'
    return f'{quien} validado.' + (f' La alineación de {r.equipo.pais} está completa: lista para jugar.' if r.completo else '')


def _a_quitar_validacion(request, partido):
    jugador = get_object_or_404(Jugador, pk=_entero(request.POST.get('jugador'), 'jugador', True), equipo__in=(partido.equipo_a, partido.equipo_b))
    gestion.quitar_validacion(partido, jugador)
    return f'Se quitó la validación de {jugador.nombre}: su capitán puede reemplazarlo.'


def _a_quitar_verificacion(request, partido):
    equipo = _equipo_del_lado(partido, request.POST.get('lado'))
    gestion.quitar_verificacion(partido, equipo)
    return f'Alineación de {equipo.pais} reabierta: hay que volver a escanear a sus jugadores.'


def _cambio(request, partido):
    cambio = get_object_or_404(partido.cambios_enviados.select_related('equipo__pais', 'sale', 'entra'), pk=_entero(request.POST.get('cambio'), 'cambio', True))
    return cambio


def _a_cambio_registrar(request, partido):
    cambio = _cambio(request, partido)
    gestion.registrar_cambio(cambio)
    return f'Cambio de {cambio.equipo.pais} registrado.'


def _a_cambio_descartar(request, partido):
    cambio = _cambio(request, partido)
    gestion.descartar_cambio(cambio)
    return f'Cambio de {cambio.equipo.pais} descartado.'


ACCIONES = {
    'iniciar': _a_iniciar, 'finalizar': _a_finalizar, 'reabrir': _a_reabrir,
    'primer_tiempo': _a_primer_tiempo, 'segundo_tiempo': _a_segundo_tiempo, 'adicional': _a_adicional,
    'incidencia': _a_incidencia, 'quitar': _a_quitar, 'anular': _a_anular, 'punto': _a_punto,
    'escanear': _a_escanear, 'quitar_validacion': _a_quitar_validacion, 'quitar_verificacion': _a_quitar_verificacion,
    'cambio_registrar': _a_cambio_registrar, 'cambio_descartar': _a_cambio_descartar,
}


@rol_requerido(roles.MESA)
@require_POST
def accion(request, pk):
    """Todo lo que la Mesa hace con un botón. Lo que falle no guarda nada y avisa; el partido se bloquea mientras tanto
    para que dos personas de la Mesa no se pisen."""
    destino = siguiente(request, reverse('panel:partido', args=[pk]))
    manejador = ACCIONES.get(request.POST.get('accion'))
    if manejador is None:
        messages.error(request, 'Acción desconocida.')
        return redirect(destino)
    with transaction.atomic():
        p = get_object_or_404(PARTIDOS.select_for_update(of=('self',)), pk=pk)
        try:
            mensaje = manejador(request, p)
        except ValidationError as e:
            messages.error(request, ' '.join(e.messages))
        else:
            messages.success(request, mensaje)
    return redirect(destino)


@rol_requerido(roles.MESA)
def validacion(request, pk):
    """Escanear el DNI o el código de estudiante de cada jugador para validarlo."""
    p = _partido_con_equipos(request, pk)
    if p is None:
        return redirect('panel:mesa')
    return render(request, 'panel/validacion.html', contexto_validacion(p))


@rol_requerido(roles.MESA)
def marcador(request, pk):
    """Edición completa del marcador (formularios por deporte): para corregir y para los casos especiales (walkover…)."""
    p = _partido_con_equipos(request, pk)
    if p is None:
        return redirect('panel:mesa')
    formularios = Marcador(p, request.POST or None)
    if request.method == 'POST' and formularios.guardar():
        messages.success(request, 'Marcador guardado.' + _aviso_de_sanciones(p))
        return redirect(request.path)
    return render(request, 'panel/marcador.html', {'partido': p, 'marcador': formularios})


@rol_requerido(roles.MESA)
def alineacion(request, pk):
    p = _partido_con_equipos(request, pk)
    if p is None:
        return redirect('panel:mesa')
    formulario = AlineacionForm(p, request.POST or None)
    if request.method == 'POST' and formulario.guardar():
        messages.success(request, 'Alineación guardada. Los jugadores se validan escaneando su DNI o código en «Validación».')
        for aviso in formulario.avisos():
            messages.warning(request, aviso)
        return redirect(request.path)
    return render(request, 'panel/alineacion.html', {'partido': p, 'alineacion': formulario})
