from django import template

from torneo import detalle as dj

register = template.Library()


@register.simple_tag
def marcador(partido):
    """Lo que va entre los dos equipos: «vs» si no empezó, «2 - 1», o «W.O.» en un walkover."""
    if partido.estado == 'programado':
        return {'texto': 'vs', 'nota': ''}
    d = partido.detalle
    if dj.es_walkover(d):
        return {'texto': 'W.O.', 'nota': ''}
    if partido.tipo_deporte == 'futbol':
        return {'texto': f'{d["goles_a"]} - {d["goles_b"]}', 'nota': ''}
    nota = f'Set {d["set_actual"]}' if partido.estado == 'en_vivo' else ''
    return {'texto': f'{d["sets_a"]} - {d["sets_b"]}', 'nota': nota}


# Barra del admin: las apps en este orden y, dentro, los modelos que más se usan primero.
ORDEN_APPS = ['torneo', 'panel']
ORDEN_MODELOS = ['Partido', 'Equipo', 'Jugador', 'Pais', 'Ciclo', 'Disciplina', 'FaseGrupo', 'VerificacionAlineacion', 'CambioEnviado', 'Capitan']


def _posicion(orden, clave):
    return orden.index(clave) if clave in orden else len(orden)


@register.simple_tag
def menu_admin(available_apps):
    """Parte `available_apps` (lo que Django ya filtra por permisos) para la barra del admin:
    `apps` van como menús desplegables y `cuenta` (usuarios y grupos) cuelga del perfil."""
    apps, cuenta = [], []
    for app in available_apps or ():
        if app['app_label'] == 'auth':
            cuenta = [m for m in app['models'] if m['admin_url']]
            continue
        modelos = sorted(app['models'], key=lambda m: _posicion(ORDEN_MODELOS, m['object_name']))
        apps.append({**app, 'models': modelos})
    apps.sort(key=lambda a: _posicion(ORDEN_APPS, a['app_label']))
    return {'apps': apps, 'cuenta': cuenta}


@register.filter
def etiqueta_incidencia(tipo, papel=''):
    """«Tarjeta amarilla», «Gol de penal»…; para el que entra o sale de un cambio, «Entra» o «Sale»."""
    from panel.presentacion import ETIQUETAS

    return {'entra': 'Entra', 'sale': 'Sale'}.get(papel) or ETIQUETAS.get(tipo, tipo)
