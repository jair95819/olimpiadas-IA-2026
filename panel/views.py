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
from torneo.models import CambioEnviado, Equipo, FaseGrupo, Jugador, MotivoInhabilitacion, Partido, VerificacionAlineacion

from . import roles
from .presentacion import ETIQUETAS, ETIQUETAS_ANULADA, contexto_gestion, contexto_validacion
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
