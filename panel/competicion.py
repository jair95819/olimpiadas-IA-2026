"""La competición (solo lectura): partidos, fase de grupos y eliminatoria de cada categoría. La comparten el capitán (se abre la categoría de su
equipo y se resaltan los suyos; cada partido lleva a su detalle de solo lectura) y la Mesa de Control (ve todo; cada partido lleva a su gestión)."""

from django.conf import settings
from django.shortcuts import render

from torneo.estadisticas import estadisticas
from torneo.models import FaseGrupo
from torneo.posiciones import posiciones

from . import roles
from .llaves import construir_llave
from .roles import rol_requerido
from .views import PARTIDOS, categorias, orden_fase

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
# Cuántos de cada grupo pasan a la eliminatoria (los que llevan la franja verde en la tabla): en fútbol los dos primeros de cada grupo y en vóley,
# que juega todos contra todos, los cuatro (ver frontend/lib/llaves.ts).
CLASIFICAN = {'futbol': 2, 'voley': 4}
VISTAS = [('partidos', 'Partidos'), ('tablas', 'Fase de Grupos'), ('eliminatoria', 'Eliminatoria'), ('estadisticas', 'Estadísticas')]

# Las tablas de estadísticas y a qué deportes aplican (como `frontend/lib/estadisticas.ts`): goles y asistencias son del fútbol; las tarjetas existen
# también en el vóley (amonestación y penalización). (clave en `torneo.estadisticas`, título, columna del total, texto vacío, deportes)
TABLAS_ESTADISTICA = [
    ('goles', 'Goles', 'Goles', 'Aún no hay goles registrados.', ('futbol',)),
    ('asistencias', 'Asistencias', 'Asist.', 'Aún no hay asistencias registradas.', ('futbol',)),
    ('amarillas', 'Tarjetas Amarillas', 'Amarillas', 'Aún no hay tarjetas amarillas.', ('futbol', 'voley')),
    ('rojas', 'Tarjetas Rojas', 'Rojas', 'Aún no hay tarjetas rojas.', ('futbol', 'voley')),
]


def tablas_de_estadistica(deporte):
    """Las tablas que tiene un deporte, en el orden de las pestañas: {clave, titulo, columna, vacio}."""
    return [
        {'clave': c, 'titulo': t, 'columna': col, 'vacio': v}
        for c, t, col, v, deportes in TABLAS_ESTADISTICA if deporte in deportes
    ]


def contexto_competicion(request, ruta_partido, suyas=frozenset(), mias=frozenset()):
    """Lo que pinta `panel/competicion.html`. `ruta_partido`: a dónde lleva cada partido (ver el tag `enlace_partido`). `suyas`: las
    categorías (disciplina, género) de las que se abre la primera; `mias`: ids de equipos que se resaltan en tablas y llaves."""
    todas = categorias()
    elegida = next(
        (c for c in todas if str(c['disciplina']) == request.GET.get('disciplina') and c['genero'] == request.GET.get('genero')),
        next((c for c in todas if (c['disciplina'], c['genero']) in suyas), todas[0] if todas else None),
    )
    vista = request.GET.get('vista') if request.GET.get('vista') in dict(VISTAS) else 'partidos'
    contexto = {
        'categorias': todas, 'elegida': elegida, 'vista': vista, 'vistas': VISTAS, 'secciones': [], 'tablas': [],
        'ruta_partido': ruta_partido,
    }

    if elegida:
        fases = sorted(
            FaseGrupo.objects.select_related('disciplina').filter(disciplina_id=elegida['disciplina'], genero=elegida['genero']),
            key=lambda f: (orden_fase(f), f.nombre),
        )
        hay_eliminatoria = any(f.tipo == FaseGrupo.Tipo.ELIMINATORIA for f in fases)
        if vista == 'tablas':
            for f in fases:
                if f.tipo == FaseGrupo.Tipo.GRUPO:
                    columnas = COLUMNAS[f.disciplina.tipo]
                    clasifican = CLASIFICAN[f.disciplina.tipo] if hay_eliminatoria else 0
                    filas = [
                        {
                            'fila': fila, 'mia': fila['equipo'].id in mias, 'clasifica': fila['posicion'] <= clasifican,
                            'celdas': [{'valor': fila[k], 'pts': k == 'pts', 'opc': opc} for k, _, opc in columnas],
                        }
                        for fila in posiciones(f)
                    ]
                    contexto['tablas'].append({
                        'fase': f, 'filas': filas,
                        'columnas': [{'titulo': t, 'pts': k == 'pts', 'opc': opc} for k, t, opc in columnas],
                    })
        elif vista == 'estadisticas':
            tablas = tablas_de_estadistica(fases[0].disciplina.tipo) if fases else []
            if tablas:
                elegida_tabla = next((t for t in tablas if t['clave'] == request.GET.get('tabla')), tablas[0])
                filas = estadisticas(elegida['disciplina'], elegida['genero'])[elegida_tabla['clave']]
                contexto.update({
                    'estadistica': elegida_tabla,
                    'estadistica_tablas': [{**t, 'activa': t['clave'] == elegida_tabla['clave']} for t in tablas],
                    'estadistica_filas': [{'fila': f, 'mia': f['equipo'].id in mias} for f in filas],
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
            if solo_eliminatoria:
                contexto['llave'] = construir_llave([p for p in partidos if p.fase_grupo.tipo == FaseGrupo.Tipo.ELIMINATORIA], mias)
        if settings.LIVESCORE_URL:
            contexto['url_llaves'] = f'{settings.LIVESCORE_URL}/eliminatoria/{elegida["disciplina"]}/{elegida["genero"]}'
    return contexto


@rol_requerido(roles.MESA)
def competicion_mesa(request):
    """Cómo va el evento, para la Mesa de Control: toda la competición, y cada partido lleva a su gestión."""
    return render(request, 'panel/competicion.html', contexto_competicion(request, 'panel:partido'))
