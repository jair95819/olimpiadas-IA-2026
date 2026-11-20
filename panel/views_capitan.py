"""Pantallas del capitán: su equipo, la alineación y los cambios de cada partido, habilitar o inhabilitar jugadores,
y la competición (solo lectura). Un capitán solo toca lo de sus equipos: cualquier otra cosa es un 404."""

from collections import Counter

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from torneo import gestion
from torneo.alineacion import AlineacionForm
from torneo.estadisticas import resumen_de_plantel
from torneo.models import Alineacion, CambioEnviado, Equipo, FaseGrupo, Jugador, Partido, VerificacionAlineacion
from torneo.posiciones import posiciones

from . import roles
from .presentacion import contexto_gestion
from .roles import rol_requerido
from .views import PARTIDOS, categorias, orden_fase

TEXTO_ESTADO = {
    'verificada': 'Alineación validada',
    'registrada': 'Alineación registrada · falta que la Mesa valide a los jugadores',
    'sin_registrar': 'Alineación sin registrar',
}


TODOS = 'todos'  # `?equipo=todos`: Mi equipo con los partidos de todos sus equipos


def _equipos(request):
    return list(
        Equipo.objects.filter(capitanes__usuario=request.user).select_related('pais', 'ciclo', 'disciplina').order_by('disciplina__nombre', 'genero')
    )


def _partidos_de(equipo):
    return PARTIDOS.filter(Q(equipo_a=equipo) | Q(equipo_b=equipo))


def con_estado_de_alineacion(partidos, equipo):
    """A cada partido le cuelga el rival y si la alineación de `equipo` está sin registrar, registrada o verificada."""
    partidos = list(partidos)
    ids = [p.id for p in partidos]
    convocados = Counter(Alineacion.objects.filter(partido_id__in=ids, jugador__equipo=equipo).values_list('partido_id', flat=True))
    verificadas = set(VerificacionAlineacion.objects.filter(partido_id__in=ids, equipo=equipo).values_list('partido_id', flat=True))
    for p in partidos:
        p.convocados = convocados[p.id]
        p.alineacion_estado = 'verificada' if p.id in verificadas else 'registrada' if convocados[p.id] else 'sin_registrar'
        p.alineacion_texto = TEXTO_ESTADO[p.alineacion_estado]
    return partidos


def _equipo_en(request, partido):
    """El equipo del capitán que juega ese partido, o 404 (no es su partido)."""
    equipo = Equipo.objects.filter(capitanes__usuario=request.user).filter(Q(partidos_como_a=partido) | Q(partidos_como_b=partido)).select_related('pais', 'ciclo', 'disciplina').first()
    if equipo is None:
        raise Http404('Ese partido no es de tu equipo.')
    return equipo


def _siguiente(request, defecto):
    siguiente = request.POST.get('next', '')
    if siguiente and url_has_allowed_host_and_scheme(siguiente, allowed_hosts={request.get_host()}):
        return siguiente
    return defecto


# --- Mi equipo, Jugadores y Resultados -------------------------------------

def _equipo_elegido(request, equipos):
    """El equipo que se está viendo: el de `?equipo=` (que se recuerda en la sesión, para que al pasar de una página a otra
    del menú siga siendo el mismo), el recordado o el primero."""
    pedido = request.GET.get('equipo')
    elegido = next((e for e in equipos if str(e.id) == (pedido or str(request.session.get('equipo_capitan')))), None)
    elegido = elegido or (equipos[0] if equipos else None)
    if elegido and pedido and str(elegido.id) == pedido:
        request.session['equipo_capitan'] = elegido.id
        request.session['capitan_todos'] = False  # elegir un equipo deja la vista de todos los deportes
    return elegido


def _pagina(request, plantilla, extra=None):
    """Una página de las del menú del capitán: la cabecera con su equipo (y las pestañas si capitanea varios) y lo suyo."""
    equipos = _equipos(request)
    equipo = _equipo_elegido(request, equipos)
    contexto = {'equipos': equipos, 'equipo': equipo}
    if equipo and extra:
        contexto.update(extra(equipo))
    return render(request, plantilla, contexto)


def _por_jugar(partidos):
    """Los que faltan jugar: primero el que se está jugando y, después, por hora. El primero es el próximo."""
    por_jugar = [p for p in partidos if p.estado != Partido.Estado.FINALIZADO]
    por_jugar.sort(key=lambda p: (p.estado != Partido.Estado.EN_VIVO, p.fecha_hora))
    return {'proximo': por_jugar[0] if por_jugar else None, 'por_delante': por_jugar[1:]}


def _partidos_de_todos(equipos):
    """Los partidos de todos sus equipos, cada uno con el estado de la alineación de su equipo (sin repetir ninguno)."""
    por_id = {}
    for equipo in equipos:
        for p in con_estado_de_alineacion(_partidos_de(equipo), equipo):
            por_id.setdefault(p.id, p)
    return list(por_id.values())


def _resumen_de(equipos):
    """Para la cabecera de «Todos los deportes»: el país y el ciclo, si todos sus equipos comparten el mismo."""
    return {
        'pais': equipos[0].pais if len({e.pais_id for e in equipos}) == 1 else None,
        'ciclo': equipos[0].ciclo if len({e.ciclo_id for e in equipos}) == 1 else None,
    }


@rol_requerido(roles.CAPITAN)
def inicio(request):
    """Mi equipo: solo lo que urge, el próximo partido (con el estado de su alineación) y los que vienen. Con varios equipos,
    la pestaña «Todos los deportes» (`?equipo=todos`, que se recuerda como el equipo elegido) junta los de todos."""
    equipos = _equipos(request)
    equipo = _equipo_elegido(request, equipos)
    varios = len(equipos) > 1
    if varios and request.GET.get('equipo') == TODOS:
        request.session['capitan_todos'] = True
    todos = varios and bool(request.session.get('capitan_todos'))
    contexto = {'equipos': equipos, 'equipo': equipo, 'con_todos': varios, 'todos': todos}
    if todos:
        contexto.update(_por_jugar(_partidos_de_todos(equipos)), resumen_equipos=_resumen_de(equipos))
    elif equipo:
        contexto.update(_por_jugar(con_estado_de_alineacion(_partidos_de(equipo), equipo)))
    return render(request, 'panel/capitan.html', contexto)


@rol_requerido(roles.CAPITAN)
def jugadores(request):
    """El plantel, con sus números y el botón de inhabilitar o habilitar."""

    def datos(equipo):
        stats = resumen_de_plantel(equipo)
        return {'plantel': [{'jugador': j, **stats[j.id]} for j in equipo.jugadores.all()]}

    return _pagina(request, 'panel/capitan_jugadores.html', datos)


@rol_requerido(roles.CAPITAN)
def resultados(request):
    """Los partidos que su equipo ya jugó, el más reciente primero."""

    def datos(equipo):
        terminados = _partidos_de(equipo).filter(estado=Partido.Estado.FINALIZADO).order_by('-fecha_hora')
        return {'finalizados': list(terminados)}

    return _pagina(request, 'panel/capitan_resultados.html', datos)


@rol_requerido(roles.CAPITAN)
@require_POST
def jugador_estado(request, pk):
    """Inhabilitar (lesión) o volver a habilitar a un jugador de su equipo."""
    jugador = get_object_or_404(Jugador.objects.filter(equipo__capitanes__usuario=request.user), pk=pk)
    jugador.habilitado = request.POST.get('habilitado') == '1'
    jugador.save(update_fields=['habilitado'])
    messages.success(
        request, f'{jugador.nombre} está habilitado de nuevo.' if jugador.habilitado
        else f'{jugador.nombre} quedó inhabilitado: no se puede convocar a una alineación nueva.',
    )
    return redirect(_siguiente(request, f'{reverse("panel:capitan_jugadores")}?equipo={jugador.equipo_id}'))


# --- Un partido: alineación y cambios -------------------------------------

def _editable(partido, equipo, verificada):
    return not verificada and partido.estado != Partido.Estado.FINALIZADO


@rol_requerido(roles.CAPITAN)
def partido(request, pk):
    p = get_object_or_404(PARTIDOS, pk=pk)
    equipo = _equipo_en(request, p)
    verificada = VerificacionAlineacion.objects.filter(partido=p, equipo=equipo).select_related('verificada_por').first()
    editable = _editable(p, equipo, verificada)

    formulario = AlineacionForm(p, request.POST or None, equipos=[equipo])
    if request.method == 'POST':
        if not editable:
            messages.error(
                request, 'La alineación ya está validada por la Mesa de Control: no se puede cambiar.' if verificada
                else 'El partido terminó: la alineación ya no se puede cambiar.',
            )
            return redirect(request.path)
        if formulario.guardar():
            messages.success(request, 'Alineación guardada. La Mesa de Control validará a tus jugadores escaneando su DNI o código.')
            for aviso in formulario.avisos():
                messages.warning(request, aviso)
            return redirect(request.path)

    contexto = {
        'partido': p, 'equipo': equipo, 'formulario': formulario, 'bloque': formulario.equipos[0], 'verificada': verificada,
        'editable': editable, 'solo_lectura': True,
        'enviados': CambioEnviado.objects.filter(partido=p, equipo=equipo).select_related('sale', 'entra').order_by('-enviado_en'),
    }
    if p.tiene_equipos:
        contexto.update(contexto_gestion(p))
        contexto['cancha'], contexto['banca'] = gestion.cancha_y_banca(p, equipo)
    return render(request, 'panel/capitan_partido.html', contexto)


@rol_requerido(roles.CAPITAN)
@require_POST
def cambio(request, pk):
    """El capitán envía un cambio de su equipo; la Mesa de Control lo ve en su buzón y lo registra con el minuto."""
    p = get_object_or_404(PARTIDOS, pk=pk)
    equipo = _equipo_en(request, p)
    destino = reverse('panel:capitan_partido', args=[pk])
    try:
        if p.estado != Partido.Estado.EN_VIVO:
            raise ValidationError('Los cambios se envían con el partido en vivo.')
        try:
            sale, entra = int(request.POST.get('sale', '')), int(request.POST.get('entra', ''))
        except ValueError:
            raise ValidationError('Elige quién sale y quién entra.')
        if CambioEnviado.objects.filter(
            partido=p, equipo=equipo, estado=CambioEnviado.Estado.PENDIENTE,
        ).filter(Q(sale_id__in=[sale, entra]) | Q(entra_id__in=[sale, entra])).exists():
            raise ValidationError('Ya enviaste un cambio con alguno de esos jugadores y la Mesa aún no lo registra.')
        CambioEnviado.objects.create(partido=p, equipo=equipo, sale_id=sale, entra_id=entra, enviado_por=request.user)
    except ValidationError as e:
        messages.error(request, ' '.join(e.messages))
    else:
        messages.success(request, 'Cambio enviado: la Mesa de Control lo registrará en el partido.')
    return redirect(destino)


# --- La competición (solo lectura) ----------------------------------------

# (clave, título, secundaria): en el celular las secundarias se ocultan (la diferencia ya resume goles, sets y puntos), como en el Livescore.
COLUMNAS = {
    'futbol': [
        ('pts', 'PTS', False), ('pj', 'PJ', False), ('g', 'PG', False), ('e', 'PE', False), ('p', 'PP', False),
        ('gf', 'GF', True), ('gc', 'GC', True), ('dg', 'DF', False),
    ],
    'voley': [
        ('pts', 'PTS', False), ('pj', 'PJ', False), ('g', 'PG', False), ('p', 'PP', False), ('sf', 'SF', True), ('sc', 'SC', True),
        ('ds', 'DS', False), ('pf', 'PF', True), ('pc', 'PC', True), ('dp', 'DP', False),
    ],
}
VISTAS = [('partidos', 'Partidos'), ('tablas', 'Fase de Grupos'), ('eliminatoria', 'Eliminatoria')]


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
def competicion(request):
    """Partidos, tablas y eliminatoria de cada categoría; se abre la de su equipo."""
    todas = categorias()
    suyas = {(e.disciplina_id, e.genero) for e in _equipos(request)}
    elegida = next(
        (c for c in todas if str(c['disciplina']) == request.GET.get('disciplina') and c['genero'] == request.GET.get('genero')),
        next((c for c in todas if (c['disciplina'], c['genero']) in suyas), todas[0] if todas else None),
    )
    vista = request.GET.get('vista') if request.GET.get('vista') in dict(VISTAS) else 'partidos'
    contexto = {'categorias': todas, 'elegida': elegida, 'vista': vista, 'vistas': VISTAS, 'secciones': [], 'tablas': []}

    if elegida:
        fases = sorted(
            FaseGrupo.objects.select_related('disciplina').filter(disciplina_id=elegida['disciplina'], genero=elegida['genero']),
            key=lambda f: (orden_fase(f), f.nombre),
        )
        mias = {e.id for e in _equipos(request)}
        if vista == 'tablas':
            for f in fases:
                if f.tipo == FaseGrupo.Tipo.GRUPO:
                    columnas = COLUMNAS[f.disciplina.tipo]
                    filas = [
                        {
                            'fila': fila, 'mia': fila['equipo'].id in mias,
                            'celdas': [{'valor': fila[k], 'pts': k == 'pts', 'opc': opc} for k, _, opc in columnas],
                        }
                        for fila in posiciones(f)
                    ]
                    contexto['tablas'].append({
                        'fase': f, 'filas': filas,
                        'columnas': [{'titulo': t, 'pts': k == 'pts', 'opc': opc} for k, t, opc in columnas],
                    })
        else:
            solo_eliminatoria = vista == 'eliminatoria'
            partidos = list(PARTIDOS.filter(fase_grupo__in=fases))
            for f in fases:
                if solo_eliminatoria and f.tipo != FaseGrupo.Tipo.ELIMINATORIA:
                    continue
                suyos = [p for p in partidos if p.fase_grupo_id == f.id]
                if suyos:
                    contexto['secciones'].append({'fase': f, 'partidos': suyos})
        if settings.LIVESCORE_URL and elegida:
            contexto['url_llaves'] = f'{settings.LIVESCORE_URL}/eliminatoria/{elegida["disciplina"]}/{elegida["genero"]}'
    return render(request, 'panel/competicion.html', contexto)
