import json

from django import template
from django.urls import reverse
from django.utils import timezone

from torneo import detalle as dj
from torneo import reloj
from torneo.gestion import set_en_juego

register = template.Library()


@register.simple_tag
def marcador(partido):
    """Lo que va entre los dos equipos: «vs» si no empezó, «2 - 1», o «W.O.» en un walkover. En vóley en vivo, los puntos del set
    en juego y, debajo, los sets ganados. `a` y `b` son el tanteo de cada equipo (None si no hay: «vs», «W.O.»): la tarjeta de
    partido apila los equipos y pone cada tanteo en la fila de su equipo."""
    if partido.estado == 'programado':
        return {'texto': 'vs', 'nota': '', 'a': None, 'b': None}
    d = partido.detalle
    if dj.es_walkover(d):
        return {'texto': 'W.O.', 'nota': '', 'a': None, 'b': None}
    if partido.tipo_deporte == 'futbol':
        return {'texto': f'{d["goles_a"]} - {d["goles_b"]}', 'nota': '', 'a': d['goles_a'], 'b': d['goles_b']}
    if partido.estado == 'en_vivo':
        # En juego: lo principal son los puntos del set en que van y lo secundario los sets ganados.
        n, a, b = set_en_juego(d, partido.fase_grupo.tipo)
        return {'texto': f'{a} - {b}', 'nota': f'Set {n} · Sets {d["sets_a"]} - {d["sets_b"]}', 'a': a, 'b': b}
    return {'texto': f'{d["sets_a"]} - {d["sets_b"]}', 'nota': '', 'a': d['sets_a'], 'b': d['sets_b']}


@register.simple_tag(takes_context=True)
def enlace_categoria(context, partido, destino='deporte'):
    """A dónde llevan los chips de un partido, como en el Livescore: el deporte, a los partidos de su categoría; la fase, a la Fase de Grupos
    si es un grupo o a la Eliminatoria si no. Es la Competición del capitán o la de la Mesa (y el Administrador), según el rol."""
    nombre = 'panel:competicion' if context.get('rol') == 'capitan' else 'panel:mesa_competicion'
    fase = partido.fase_grupo
    vista = 'partidos' if destino == 'deporte' else ('tablas' if fase.tipo == 'grupo' else 'eliminatoria')
    return f'{reverse(nombre)}?disciplina={fase.disciplina_id}&genero={fase.genero}&vista={vista}'


@register.simple_tag
def enlace_partido(partido, nombre):
    """A dónde lleva un partido en la Competición: al detalle de solo lectura del capitán o a la gestión de la Mesa (`nombre`, una ruta del
    panel). La gestión pide los dos equipos: sin ellos no hay enlace («»), la tarjeta se ve pero no lleva a ningún lado."""
    if nombre == 'panel:partido' and not partido.tiene_equipos:
        return ''
    return reverse(nombre, args=[partido.pk])


@register.simple_tag
def reloj_partido(partido):
    """El reloj de un partido de fútbol en vivo para pintarlo: el período, el minuto («23'», «15+2'», «Entretiempo») y
    `datos`, lo que `panel.js` necesita para seguir el reloj segundo a segundo sin volver a pedir la página. None si no hay."""
    if partido.estado != 'en_vivo' or partido.tipo_deporte != 'futbol' or dj.es_walkover(partido.detalle):
        return None
    marcas = partido.detalle.get('reloj')
    if not marcas:
        return None
    ahora = timezone.now()
    return {
        **reloj.estado(marcas, ahora),
        'adicional_1t': marcas['adicional_1t'], 'adicional_2t': marcas['adicional_2t'],
        'datos': json.dumps({'reloj': marcas, 'ahora': int(ahora.timestamp() * 1000)}),
    }


# Menú del admin: las apps en este orden y, dentro, los modelos que más se usan primero.
ORDEN_APPS = ['torneo', 'panel']
ORDEN_MODELOS = ['Partido', 'Equipo', 'Jugador', 'Pais', 'Ciclo', 'Disciplina', 'FaseGrupo', 'VerificacionAlineacion', 'CambioEnviado', 'Capitan']


def _posicion(orden, clave):
    return orden.index(clave) if clave in orden else len(orden)


@register.simple_tag(takes_context=True)
def menu_admin(context, available_apps):
    """Parte `available_apps` (lo que Django ya filtra por permisos) para el menú del admin: `apps` y `cuenta` (usuarios y
    grupos, que no salen como app de «Autenticación») van en la barra lateral y en el cajón del celular. Cada modelo trae
    `activo` si la página abierta es suya (su lista, su alta o una ficha), para resaltarlo. `perfil_url` es adonde lleva «Mi
    perfil»: la ficha propia o, si no puede editar usuarios, cambiar la contraseña (nunca un 403)."""
    request = context.get('request')
    ruta = request.path if request else ''
    usuario = context.get('user')
    if usuario is not None and usuario.has_perm('auth.change_user'):
        perfil_url = reverse('admin:auth_user_change', args=[usuario.pk])
    else:
        perfil_url = reverse('admin:password_change')
    apps, cuenta = [], []
    for app in available_apps or ():
        if app['app_label'] == 'auth':
            cuenta = [{**m, 'activo': ruta.startswith(m['admin_url'])} for m in app['models'] if m['admin_url']]
            continue
        modelos = sorted(app['models'], key=lambda m: _posicion(ORDEN_MODELOS, m['object_name']))
        modelos = [{**m, 'activo': bool(m['admin_url']) and ruta.startswith(m['admin_url'])} for m in modelos]
        apps.append({**app, 'models': modelos})
    apps.sort(key=lambda a: _posicion(ORDEN_APPS, a['app_label']))
    return {'apps': apps, 'cuenta': cuenta, 'perfil_url': perfil_url}


@register.filter
def etiqueta_incidencia(tipo, papel=''):
    """«Tarjeta amarilla», «Gol de penal»…; para el que entra o sale de un cambio, «Entra» o «Sale»."""
    from panel.presentacion import ETIQUETAS

    return {'entra': 'Entra', 'sale': 'Sale'}.get(papel) or ETIQUETAS.get(tipo, tipo)


@register.filter
def es_final(fase):
    """La final de la competición: la de dorado y negro, como en el Livescore (`esFinal` en frontend/lib/competicion/llaves.ts)."""
    nombre = fase.nombre.lower()
    return fase.tipo == 'eliminatoria' and 'final' in nombre and 'semi' not in nombre
