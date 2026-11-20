"""Incidencias de un partido (goles, tarjetas, cambios, tiempos muertos…): anotarlas con un botón, quitarlas y anularlas."""

from copy import deepcopy

from django.core.exceptions import ValidationError
from django.utils import timezone

from .. import detalle as dj
from .. import reloj as reloj_futbol
from .cancha import cancha_y_banca
from .estado import exigir_en_vivo
from .voley import set_en_juego

GOLES = ('GOL', 'PENAL')  # suman al equipo que los hace; el AUTOGOL suma al rival
OTRO = {'A': 'B', 'B': 'A'}


def _orden(i):
    return (i['set'], i['puntos_a'] + i['puntos_b']) if 'set' in i else (i['minuto'], i.get('adicional', 0))


def _minuto_del_reloj(d, ahora=None):
    """{'minuto': 8} o {'minuto': 15, 'adicional': 2}: el momento del reloj del detalle `d` para una incidencia nueva."""
    if not d.get('reloj'):
        raise ValidationError('Este partido no tiene reloj, así que no hay minuto que anotar: se corrige en «Edición completa».')
    minuto, adicional = reloj_futbol.minuto(d['reloj'], ahora or timezone.now())
    return {'minuto': minuto, **({'adicional': adicional} if adicional else {})}


# Quien anota (gol, gol de penal o autogol) o da la asistencia tiene que estar en la cancha; un suplente que no ha entrado
# solo puede ser amonestado (tarjetas) o entrar con un cambio.
SOLO_EN_CANCHA = ('GOL', 'PENAL', 'AUTOGOL')


def _validar_quien_juega(partido, lado, tipo, jugador, asistencia):
    cancha, _ = cancha_y_banca(partido, partido._equipo_del_lado(lado))
    en_cancha = {j.id for j in cancha}
    if any(quien is not None and quien not in en_cancha for quien in (jugador, asistencia)):
        raise ValidationError(
            'Solo un jugador que está en la cancha puede anotar o dar la asistencia: un suplente que no ha entrado solo puede ser amonestado.'
        )


def _validar_cambio(partido, lado, sale, entra):
    """Un cambio saca a alguien que está en la cancha y mete a un suplente disponible (de la banca; en fútbol, que no haya
    salido ya). Se mira con los cambios ya registrados."""
    cancha, banca = cancha_y_banca(partido, partido._equipo_del_lado(lado))
    if sale not in {j.id for j in cancha}:
        raise ValidationError('Solo puede salir un jugador que está en la cancha.')
    if entra not in {j.id for j in banca}:
        raise ValidationError('Solo puede entrar un suplente disponible: uno de la banca que no haya jugado ya (en fútbol, quien salió no vuelve).')


def agregar_incidencia(partido, lado, tipo, jugador=None, entra=None, asistencia=None, minuto=None, ahora=None):
    """Anota una incidencia. En fútbol los goles (y el autogol, al rival) suben el marcador y el minuto sale del reloj del
    partido (con su tiempo adicional, si cayó ahí); `minuto` solo se pasa para fijarlo a mano. En vóley el set y el marcador
    del set salen de los puntos ya jugados."""
    exigir_en_vivo(partido)
    if lado not in dj.LADOS:
        raise ValidationError('Elige el equipo.')
    if tipo == 'CAMBIO' and jugador is not None and entra is not None:
        _validar_cambio(partido, lado, jugador, entra)  # si falta alguno, avisa la validación del detalle
    elif tipo in SOLO_EN_CANCHA:
        _validar_quien_juega(partido, lado, tipo, jugador, asistencia)
    d = deepcopy(partido.detalle)
    i = {'equipo': lado, 'tipo': tipo}
    for clave, valor in (('jugador', jugador), ('entra', entra), ('asistencia', asistencia)):
        if valor is not None:
            i[clave] = valor

    if partido.tipo_deporte == 'futbol':
        i.update({'minuto': minuto} if minuto is not None else _minuto_del_reloj(d, ahora))
        if tipo in GOLES:
            d[f'goles_{lado.lower()}'] += 1
        elif tipo == 'AUTOGOL':
            d[f'goles_{OTRO[lado].lower()}'] += 1
    else:
        n, a, b = set_en_juego(d, partido.fase_grupo.tipo)
        i.update({'set': n, 'puntos_a': a, 'puntos_b': b})

    d['incidencias'].append(i)
    d['incidencias'].sort(key=_orden)  # estable: las del mismo momento conservan su orden
    partido.detalle = d
    partido.save()


def token_de(i, indice):
    """Identifica una incidencia para quitarla: su lugar en la lista más su contenido, por si la lista cambió entre tanto."""
    cuando = reloj_futbol.texto_de(i['minuto'], i.get('adicional', 0)) if 'minuto' in i else f'{i["set"]}-{i["puntos_a"]}-{i["puntos_b"]}'
    return f'{indice}:{i["equipo"]}:{i["tipo"]}:{cuando}'


def _incidencia_del_token(d, token):
    """(índice, incidencia) a la que apunta el token, o ValidationError si la lista cambió entre tanto."""
    try:
        indice = int(token.split(':', 1)[0])
        i = d['incidencias'][indice]
        if token_de(i, indice) != token:
            raise ValueError
    except (ValueError, IndexError, AttributeError):
        raise ValidationError('La lista de incidencias cambió: recarga la página e inténtalo de nuevo.')
    return indice, i


def _goles_que_suma(i):
    """La clave del marcador a la que suma una incidencia de fútbol (el autogol, al rival), o None si no suma."""
    if i['tipo'] in GOLES:
        return f'goles_{i["equipo"].lower()}'
    return f'goles_{OTRO[i["equipo"]].lower()}' if i['tipo'] == 'AUTOGOL' else None


def quitar_incidencia(partido, token):
    """Borra una incidencia de vóley. En fútbol las incidencias no se borran: se anulan (`anular_incidencia`)."""
    exigir_en_vivo(partido)
    if partido.tipo_deporte == 'futbol':
        raise ValidationError('En fútbol una incidencia no se borra: se anula, y queda anotada como anulada.')
    d = deepcopy(partido.detalle)
    indice, _ = _incidencia_del_token(d, token)
    del d['incidencias'][indice]
    partido.detalle = d
    partido.save()


def anular_incidencia(partido, token, razon=None, ahora=None):
    """Anula una incidencia de fútbol: queda marcada `anulada` (se ve tachada) y se anota una incidencia nueva
    («Gol anulado», «Tarjeta amarilla anulada»…) en el minuto del reloj, con la razón si se dio. Un gol anulado baja el
    marcador y deja de contar en las estadísticas. Devuelve la anulación anotada."""
    exigir_en_vivo(partido)
    if partido.tipo_deporte != 'futbol':
        raise ValidationError('Las anulaciones son de fútbol: en vóley la incidencia se quita.')
    d = deepcopy(partido.detalle)
    _, i = _incidencia_del_token(d, token)
    if i['tipo'] == 'ANULACION' or i.get('anulada'):
        raise ValidationError('Esa incidencia ya está anulada.')
    if razon and razon not in dj.RAZONES_DE[i['tipo']]:
        raise ValidationError('Esa razón no corresponde a lo que se anula.')
    i['anulada'] = True
    if (clave := _goles_que_suma(i)):
        d[clave] = max(0, d[clave] - 1)  # sin pasar de 0, por si el marcador se ajustó a mano
    anulacion = {'equipo': i['equipo'], 'tipo': 'ANULACION', 'anula': i['tipo'], **_minuto_del_reloj(d, ahora)}
    if razon:
        anulacion['razon'] = razon
    if 'jugador' in i:
        anulacion['jugador'] = i['jugador']
    d['incidencias'].append(anulacion)
    d['incidencias'].sort(key=_orden)
    partido.detalle = d
    partido.save()
    return anulacion
