from collections import Counter

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from torneo import gestion
from torneo.alineacion import AlineacionForm
from torneo.marcador import Marcador
from torneo.models import CambioEnviado, FaseGrupo, Jugador, Partido, VerificacionAlineacion

from . import roles
from .presentacion import ETIQUETAS, contexto_gestion, contexto_validacion
from .roles import rol_requerido

PARTIDOS = Partido.objects.select_related(
    'fase_grupo__disciplina', 'equipo_a__pais', 'equipo_a__ciclo', 'equipo_b__pais', 'equipo_b__ciclo',
)


class Entrar(LoginView):
    template_name = 'panel/entrar.html'
    redirect_authenticated_user = True


class Clave(PasswordChangeView):
    """Cambiar la propia contraseña (Mesa y Capitanes no entran al admin, donde está la de Django)."""

    template_name = 'panel/clave.html'
    success_url = reverse_lazy('panel:inicio')

    def form_valid(self, form):
        messages.success(self.request, 'Contraseña cambiada.')
        return super().form_valid(form)


@require_POST
def salir(request):
    logout(request)
    return redirect('panel:entrar')


def inicio(request):
    """Cada rol cae en su pantalla."""
    if not request.user.is_authenticated:
        return redirect('panel:entrar')
    rol = roles.rol_de(request.user)
    if rol == roles.ADMINISTRADOR:
        return redirect('admin:index')
    if rol == roles.MESA:
        return redirect('panel:mesa')
    if rol == roles.CAPITAN:
        return redirect('panel:capitan')
    return render(request, 'panel/sin_rol.html', status=403)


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
    """Grupos primero, luego semifinal y final (como el Livescore)."""
    nombre = fase.nombre.lower()
    if fase.tipo == FaseGrupo.Tipo.GRUPO:
        return 0
    return 1 if 'semi' in nombre else 2 if 'final' in nombre else 3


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


@rol_requerido(roles.MESA)
def mesa(request):
    todas = categorias()
    en_vivo = con_avisos(PARTIDOS.filter(estado=Partido.Estado.EN_VIVO))
    # Sin elegir, se abre la categoría que está jugando; si no hay ninguna en vivo, la primera.
    de_en_vivo = (en_vivo[0].fase_grupo.disciplina_id, en_vivo[0].fase_grupo.genero) if en_vivo else None
    elegida = next(
        (c for c in todas if str(c['disciplina']) == request.GET.get('disciplina') and c['genero'] == request.GET.get('genero')),
        next((c for c in todas if (c['disciplina'], c['genero']) == de_en_vivo), todas[0] if todas else None),
    )
    secciones = []
    if elegida:
        partidos = con_avisos(PARTIDOS.filter(fase_grupo__disciplina_id=elegida['disciplina'], fase_grupo__genero=elegida['genero']))
        fases = sorted(
            FaseGrupo.objects.filter(disciplina_id=elegida['disciplina'], genero=elegida['genero']), key=lambda f: (orden_fase(f), f.nombre),
        )
        secciones = [{'fase': f, 'partidos': [p for p in partidos if p.fase_grupo_id == f.id]} for f in fases]
        secciones = [s for s in secciones if s['partidos']]
    return render(request, 'panel/mesa.html', {
        'categorias': todas, 'elegida': elegida, 'en_vivo': en_vivo, 'secciones': secciones,
    })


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


def _a_incidencia(request, partido):
    p = request.POST
    tipo = p.get('tipo')
    gestion.agregar_incidencia(
        partido, p.get('lado'), tipo,
        jugador=_entero(p.get('jugador'), 'jugador'), entra=_entero(p.get('entra'), 'entra'),
        asistencia=_entero(p.get('asistencia'), 'asistencia'), minuto=_entero(p.get('minuto'), 'minuto'),
    )
    return f'Registrado: {ETIQUETAS.get(tipo, "incidencia").lower()}.'


def _a_quitar(request, partido):
    gestion.quitar_incidencia(partido, request.POST.get('token', ''))
    return 'Incidencia quitada.'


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
    gestion.registrar_cambio(cambio, minuto=_entero(request.POST.get('minuto'), 'minuto'))
    return f'Cambio de {cambio.equipo.pais} registrado.'


def _a_cambio_descartar(request, partido):
    cambio = _cambio(request, partido)
    gestion.descartar_cambio(cambio)
    return f'Cambio de {cambio.equipo.pais} descartado.'


ACCIONES = {
    'iniciar': _a_iniciar, 'finalizar': _a_finalizar, 'reabrir': _a_reabrir,
    'incidencia': _a_incidencia, 'quitar': _a_quitar, 'punto': _a_punto,
    'escanear': _a_escanear, 'quitar_validacion': _a_quitar_validacion, 'quitar_verificacion': _a_quitar_verificacion,
    'cambio_registrar': _a_cambio_registrar, 'cambio_descartar': _a_cambio_descartar,
}


@rol_requerido(roles.MESA)
@require_POST
def accion(request, pk):
    """Todo lo que la Mesa hace con un botón. Lo que falle no guarda nada y avisa; el partido se bloquea mientras tanto
    para que dos personas de la Mesa no se pisen."""
    siguiente = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(siguiente, allowed_hosts={request.get_host()}) or not siguiente:
        siguiente = reverse('panel:partido', args=[pk])
    manejador = ACCIONES.get(request.POST.get('accion'))
    if manejador is None:
        messages.error(request, 'Acción desconocida.')
        return redirect(siguiente)
    with transaction.atomic():
        p = get_object_or_404(PARTIDOS.select_for_update(of=('self',)), pk=pk)
        try:
            mensaje = manejador(request, p)
        except ValidationError as e:
            messages.error(request, ' '.join(e.messages))
        else:
            messages.success(request, mensaje)
    return redirect(siguiente)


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
        messages.success(request, 'Marcador guardado.')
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


# --- Mesa de Control: avisos ----------------------------------------------

@rol_requerido(roles.MESA)
def cambios(request):
    """Los cambios que enviaron los capitanes: los pendientes para registrar y los últimos ya atendidos."""
    base = CambioEnviado.objects.select_related(
        'partido__fase_grupo__disciplina', 'partido__equipo_a__pais', 'partido__equipo_b__pais', 'equipo__pais', 'sale', 'entra',
    )
    pendientes = list(base.filter(estado=CambioEnviado.Estado.PENDIENTE))
    for c in pendientes:
        c.pide_minuto = c.partido.tipo_deporte == 'futbol'
    return render(request, 'panel/cambios.html', {
        'pendientes': pendientes,
        'atendidos': base.exclude(estado=CambioEnviado.Estado.PENDIENTE).order_by('-enviado_en')[:15],
    })


@rol_requerido(roles.MESA)
def inhabilitados(request):
    jugadores = Jugador.objects.filter(habilitado=False).select_related('equipo__pais', 'equipo__ciclo', 'equipo__disciplina').order_by(
        'equipo__disciplina__nombre', 'equipo__genero', 'equipo__pais__nombre', 'dorsal',
    )
    return render(request, 'panel/inhabilitados.html', {'jugadores': jugadores})
