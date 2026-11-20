"""Operaciones de la Mesa de Control sobre un partido: iniciar, anotar goles e incidencias con un botón, sumar puntos
de vóley, llevar el reloj de fútbol (dos tiempos de 15 minutos, `torneo/reloj.py`), finalizar, validar a los jugadores
escaneando su DNI o código y registrar los cambios que envían los capitanes.

Cada operación arma el nuevo `detalle` a partir del actual y lo guarda con `Partido.save()`, que lo valida igual que
cualquier otra vía (formas del JSON, reglas de vóley, jugadores en la alineación…). Si algo falla lanza
`ValidationError` y no se guarda nada. Lo que se anota aquí es lo que lee el Livescore.
"""

import re
from copy import deepcopy
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from . import detalle as dj
from . import reglas
from . import reloj as reloj_futbol
from .models import Alineacion, CambioEnviado, Jugador, Partido, VerificacionAlineacion

GOLES = ('GOL', 'PENAL')  # suman al equipo que los hace; el AUTOGOL suma al rival
OTRO = {'A': 'B', 'B': 'A'}


# --- estado ---------------------------------------------------------------

def _en_vivo(partido):
    """Las incidencias y los puntos solo se anotan con el partido en vivo y sin walkover."""
    if partido.estado != Partido.Estado.EN_VIVO:
        raise ValidationError('El partido no está en vivo: inícialo primero.' if partido.estado == Partido.Estado.PROGRAMADO
                              else 'El partido ya terminó: reábrelo para corregirlo.')
    if dj.es_walkover(partido.detalle):
        raise ValidationError('Este partido se resolvió por walkover: se corrige en «Edición completa».')


def _con_reloj(partido, cambiar):
    """Aplica `cambiar(reloj)` al reloj del partido de fútbol y deja el resultado en su `detalle` (sin guardar)."""
    d = deepcopy(partido.detalle)
    d['reloj'] = cambiar(d['reloj'])
    partido.detalle = d


def iniciar(partido, ahora=None):
    """Pone el partido en vivo. En fútbol, empieza a correr el primer tiempo."""
    if partido.estado != Partido.Estado.PROGRAMADO:
        raise ValidationError('Solo un partido programado se puede iniciar.')
    partido.estado = Partido.Estado.EN_VIVO
    if partido.tipo_deporte == 'futbol':
        d = deepcopy(partido.detalle) or dj.plantilla('futbol')
        d['reloj'] = reloj_futbol.nuevo(ahora or timezone.now())
        partido.detalle = d
    partido.save()


def finalizar(partido, desempate=None, ahora=None):
    """Termina el partido (y detiene el reloj, en fútbol). `desempate` ('A' o 'B') solo cuenta si el resultado queda empatado
    (penales en eliminatoria)."""
    if partido.estado != Partido.Estado.EN_VIVO:
        raise ValidationError('Solo un partido en vivo se puede finalizar.')
    partido.estado = Partido.Estado.FINALIZADO
    partido.ganador = None  # se completa solo si el resultado decide
    if desempate in dj.LADOS and not dj.es_walkover(partido.detalle) and dj.lado_ganador(partido.tipo_deporte, partido.detalle) is None:
        partido.ganador = partido._equipo_del_lado(desempate)
    if partido.tipo_deporte == 'futbol' and partido.detalle.get('reloj'):
        _con_reloj(partido, lambda r: reloj_futbol.finalizar(r, ahora or timezone.now()))
    partido.save()


def reabrir(partido, ahora=None):
    if partido.estado != Partido.Estado.FINALIZADO:
        raise ValidationError('Solo un partido finalizado se puede reabrir.')
    if dj.es_walkover(partido.detalle):
        raise ValidationError('Un walkover se corrige en «Edición completa».')
    partido.estado = Partido.Estado.EN_VIVO
    partido.ganador = None
    if partido.tipo_deporte == 'futbol' and partido.detalle.get('reloj'):
        _con_reloj(partido, lambda r: reloj_futbol.reanudar(r, ahora or timezone.now()))
    partido.save()


# --- reloj de fútbol -------------------------------------------------------

def _reloj_en_vivo(partido):
    """El reloj solo se toca con un partido de fútbol en vivo que lo tenga."""
    _en_vivo(partido)
    if partido.tipo_deporte != 'futbol':
        raise ValidationError('El reloj es de fútbol: el vóley se juega por sets.')
    if not partido.detalle.get('reloj'):
        raise ValidationError('Este partido no tiene reloj: se corrige en «Edición completa».')


def finalizar_primer_tiempo(partido, ahora=None):
    _reloj_en_vivo(partido)
    _con_reloj(partido, lambda r: reloj_futbol.finalizar_primer_tiempo(r, ahora or timezone.now()))
    partido.save()


def iniciar_segundo_tiempo(partido, ahora=None):
    _reloj_en_vivo(partido)
    _con_reloj(partido, lambda r: reloj_futbol.iniciar_segundo_tiempo(r, ahora or timezone.now()))
    partido.save()


def tiempo_adicional(partido, tiempo, delta):
    """Sube o baja un minuto el tiempo adicional que anunció el árbitro para el tiempo 1 o 2."""
    _reloj_en_vivo(partido)
    if tiempo not in (1, 2):
        raise ValidationError('Elige el tiempo (1 o 2).')
    _con_reloj(partido, lambda r: reloj_futbol.con_adicional(r, tiempo, r[f'adicional_{tiempo}t'] + delta))
    partido.save()


# --- incidencias ----------------------------------------------------------

def _terminado(parcial, fase_tipo):
    return reglas.set_terminado(parcial['puntos_a'], parcial['puntos_b'], reglas.OBJETIVO_SET[fase_tipo][parcial['set'] - 1])


def set_en_juego(detalle, fase_tipo):
    """(n.º de set, puntos A, puntos B) del set que se está jugando; terminado el partido, el último set."""
    parciales = detalle['parciales']
    if not parciales:
        return 1, 0, 0
    ultimo = parciales[-1]
    if _terminado(ultimo, fase_tipo) and not reglas.resumen_voley(parciales, fase_tipo)['terminado']:
        return ultimo['set'] + 1, 0, 0
    return ultimo['set'], ultimo['puntos_a'], ultimo['puntos_b']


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
    _en_vivo(partido)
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
    _en_vivo(partido)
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
    _en_vivo(partido)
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


# --- vóley ----------------------------------------------------------------

def punto_voley(partido, lado, delta=1):
    """Suma (o quita, con delta=-1) un punto al equipo en el set en juego. Al completarse un set empieza el siguiente."""
    _en_vivo(partido)
    if partido.tipo_deporte != 'voley':
        raise ValidationError('Los puntos son de vóley.')
    if lado not in dj.LADOS:
        raise ValidationError('Elige el equipo.')
    fase_tipo = partido.fase_grupo.tipo
    d = deepcopy(partido.detalle)
    parciales = d['parciales']
    clave = f'puntos_{lado.lower()}'

    if delta > 0:
        if reglas.resumen_voley(parciales, fase_tipo)['terminado']:
            raise ValidationError('El partido ya terminó: un equipo ganó 2 sets. Finalízalo.')
        if parciales and not _terminado(parciales[-1], fase_tipo):
            actual = parciales[-1]
        else:
            actual = {'set': len(parciales) + 1, 'puntos_a': 0, 'puntos_b': 0}
            parciales.append(actual)
        actual[clave] += 1
    else:
        if not parciales:
            raise ValidationError('Todavía no hay puntos que quitar.')
        actual = parciales[-1]
        if actual[clave] == 0:
            raise ValidationError('Ese equipo no tiene puntos en el último set.')
        actual[clave] -= 1
        if actual['puntos_a'] == actual['puntos_b'] == 0:
            parciales.pop()

    resumen = reglas.resumen_voley(parciales, fase_tipo)  # puede lanzar ValidationError
    d.update({'sets_a': resumen['sets_a'], 'sets_b': resumen['sets_b'], 'set_actual': resumen['set_actual']})
    partido.detalle = d
    partido.save()


# --- validación de jugadores por escaneo ---------------------------------

@dataclass
class Escaneo:
    """Qué pasó con un código leído: `ya` si el jugador ya estaba validado; `completo` si con él la alineación de su
    equipo quedó entera validada (lista para jugar)."""

    jugador: object
    equipo: object
    ya: bool = False
    completo: bool = False


def _solo_digitos(texto):
    return re.sub(r'\D', '', texto or '')


def _coincide(jugador, leido, digitos, dnis):
    """¿El código leído es el DNI o el código de estudiante de este jugador?

    - DNI: el texto leído, o sus 8 dígitos (un DNI con dígito verificador, «12345678-9», se lee como el DNI).
    - Código de estudiante: el mismo texto sin distinguir mayúsculas, o los mismos dígitos: el prefijo («N-20231234» frente a
      «20231234») no cuenta, deben coincidir los números.
    """
    if jugador.dni and jugador.dni in dnis:
        return True
    if jugador.codigo:
        return jugador.codigo.upper() == leido.upper() or bool(digitos and _solo_digitos(jugador.codigo) == digitos)
    return False


def escanear(partido, codigo, usuario=None):
    """Valida al jugador cuyo DNI o código de estudiante es `codigo`, entre los dos equipos del partido.

    El código de estudiante se compara por sus dígitos (el prefijo «N-» no cuenta). Lanza ValidationError, sin tocar nada,
    si el código no coincide con nadie o con más de uno, si el jugador es del plantel
    pero no está en la alineación enviada (no puede ingresar al encuentro: su capitán debe ajustar la alineación) o si está
    inhabilitado. Cuando el último jugador de un equipo queda validado, la alineación de ese equipo queda validada.
    """
    if partido.estado == Partido.Estado.FINALIZADO:
        raise ValidationError('El partido ya terminó.')
    if not partido.tiene_equipos or dj.es_walkover(partido.detalle):
        raise ValidationError('Este partido no tiene alineaciones que validar.')
    leido = (codigo or '').strip()
    if not leido:
        raise ValidationError('Escanea o escribe un DNI o un código de estudiante.')
    digitos = _solo_digitos(leido)
    con_verificador = re.fullmatch(r'(\d{8})[-_ /]\d', leido)
    dnis = {leido, digitos if len(digitos) == 8 else None, con_verificador.group(1) if con_verificador else None} - {None}

    # Son pocos jugadores (los dos equipos): se comparan en Python para poder ignorar el prefijo del código de estudiante.
    encontrados = [
        j for j in Jugador.objects.filter(equipo__in=(partido.equipo_a, partido.equipo_b)).select_related('equipo__pais')
        if _coincide(j, leido, digitos, dnis)
    ]
    if not encontrados:
        raise ValidationError(f'«{leido}» no coincide con ningún jugador de este partido: no puede ingresar al encuentro.')
    if len(encontrados) > 1:
        raise ValidationError(f'«{leido}» coincide con más de un jugador: revisa sus datos en el administrador.')
    jugador = encontrados[0]
    equipo = jugador.equipo

    convocado = Alineacion.objects.filter(partido=partido, jugador=jugador).first()
    if convocado is None:
        raise ValidationError(
            f'{jugador.nombre} ({equipo.pais}) es del plantel, pero no está en la alineación enviada: no puede ingresar al '
            'encuentro. Su capitán debe ajustar la alineación para reemplazarlo o incluirlo.'
        )
    if not jugador.disponible:
        raise ValidationError(
            f'{jugador.nombre} ({equipo.pais}) está inhabilitado y no puede ingresar al encuentro ({jugador.inhabilitacion.lower()}). '
            'Su capitán debe reemplazarlo.'
        )
    if convocado.validado:
        return Escaneo(jugador, equipo, ya=True)

    with transaction.atomic():
        # Por consulta y no con save(): validar no cambia la alineación (y `Alineacion.clean` rechaza cambios si ya está validada).
        Alineacion.objects.filter(pk=convocado.pk).update(validado_en=timezone.now(), validado_por=usuario)
        completo = _validar_si_esta_completa(partido, equipo, usuario)
    return Escaneo(jugador, equipo, completo=completo)


def _validar_si_esta_completa(partido, equipo, usuario=None):
    """Si todos los convocados del equipo están validados, valida su alineación. True si queda validada."""
    suyos = partido.alineacion.filter(jugador__equipo=equipo)
    if not suyos.exists() or suyos.filter(validado_en__isnull=True).exists():
        return False
    VerificacionAlineacion.objects.get_or_create(partido=partido, equipo=equipo, defaults={'verificada_por': usuario})
    return True


def quitar_validacion(partido, jugador):
    """Le quita la validación a un jugador (por ejemplo, para que su capitán lo reemplace). La alineación del equipo
    deja de estar validada hasta que se vuelva a escanear."""
    convocado = partido.alineacion.filter(jugador=jugador).first()
    if convocado is None:
        raise ValidationError('Ese jugador no está en la alineación.')
    with transaction.atomic():
        Alineacion.objects.filter(pk=convocado.pk).update(validado_en=None, validado_por=None)
        VerificacionAlineacion.objects.filter(partido=partido, equipo=jugador.equipo).delete()


def quitar_verificacion(partido, equipo):
    """Reabre la alineación de un equipo: le quita la validación a todos sus jugadores (hay que volver a escanearlos)."""
    with transaction.atomic():
        partido.alineacion.filter(jugador__equipo=equipo).update(validado_en=None, validado_por=None)
        VerificacionAlineacion.objects.filter(partido=partido, equipo=equipo).delete()


def verificar(partido, equipo, usuario=None):
    """Atajo sin escaneo: valida a todos los convocados del equipo (lo usan la demo y los tests; la Mesa valida escaneando)."""
    if equipo.id not in (partido.equipo_a_id, partido.equipo_b_id):
        raise ValidationError('Ese equipo no juega este partido.')
    suyos = partido.alineacion.filter(jugador__equipo=equipo)
    if not suyos.exists():
        raise ValidationError(f'{equipo.pais} no tiene jugadores convocados: registra su alineación antes de validarla.')
    with transaction.atomic():
        suyos.filter(validado_en__isnull=True).update(validado_en=timezone.now(), validado_por=usuario)
        _validar_si_esta_completa(partido, equipo, usuario)


# --- cambios enviados por los capitanes -----------------------------------

@transaction.atomic
def registrar_cambio(cambio, minuto=None, ahora=None):
    """Pasa un cambio enviado a incidencia del partido y lo marca registrado. En fútbol queda en el minuto del reloj al
    registrarlo (la Mesa lo corrige en «Edición completa» si hace falta)."""
    if cambio.estado != CambioEnviado.Estado.PENDIENTE:
        raise ValidationError('Ese cambio ya se atendió.')
    # El partido se lee de nuevo: el que cuelga del cambio puede traer un detalle viejo.
    partido = Partido.objects.select_related('fase_grupo__disciplina', 'equipo_a', 'equipo_b').get(pk=cambio.partido_id)
    lado = 'A' if cambio.equipo_id == partido.equipo_a_id else 'B'
    agregar_incidencia(partido, lado, 'CAMBIO', jugador=cambio.sale_id, entra=cambio.entra_id, minuto=minuto, ahora=ahora)
    cambio.estado = CambioEnviado.Estado.REGISTRADO
    cambio.save(update_fields=['estado'])


def descartar_cambio(cambio):
    if cambio.estado != CambioEnviado.Estado.PENDIENTE:
        raise ValidationError('Ese cambio ya se atendió.')
    cambio.estado = CambioEnviado.Estado.DESCARTADO
    cambio.save(update_fields=['estado'])


# --- quién está en la cancha ----------------------------------------------

def cancha_y_banca(partido, equipo):
    """(en la cancha, en la banca): jugadores convocados de `equipo`, según los cambios ya registrados.

    Cancha = titulares, menos los que salieron y más los que entraron. Banca = el resto de convocados; en fútbol, quien
    ya salió no vuelve a entrar (en vóley sí). Sirve para ofrecer solo opciones sensatas al enviar un cambio.
    """
    convocados = list(partido.alineacion.filter(jugador__equipo=equipo).select_related('jugador'))
    por_id = {a.jugador_id: a.jugador for a in convocados}
    cancha = {a.jugador_id for a in convocados if a.titular}
    salieron = set()
    if not dj.es_walkover(partido.detalle):
        lado = 'A' if equipo.id == partido.equipo_a_id else 'B'
        for i in partido.detalle.get('incidencias', ()):
            if i['equipo'] == lado and i['tipo'] == 'CAMBIO' and not i.get('anulada'):
                cancha.discard(i['jugador'])
                cancha.add(i['entra'])
                salieron.add(i['jugador'])
    voley = partido.tipo_deporte == 'voley'
    return (
        [por_id[i] for i in sorted(cancha, key=lambda i: (por_id[i].dorsal or 999, por_id[i].nombre)) if i in por_id],
        [a.jugador for a in convocados if a.jugador_id not in cancha and (voley or a.jugador_id not in salieron)],
    )
