"""Estado del partido y reloj de fútbol: iniciar, finalizar, reabrir, los dos tiempos y el tiempo adicional que anuncia el árbitro."""

from copy import deepcopy

from django.core.exceptions import ValidationError
from django.utils import timezone

from .. import detalle as dj
from .. import reloj as reloj_futbol
from ..models import Partido


def exigir_en_vivo(partido):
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

def _relojexigir_en_vivo(partido):
    """El reloj solo se toca con un partido de fútbol en vivo que lo tenga."""
    exigir_en_vivo(partido)
    if partido.tipo_deporte != 'futbol':
        raise ValidationError('El reloj es de fútbol: el vóley se juega por sets.')
    if not partido.detalle.get('reloj'):
        raise ValidationError('Este partido no tiene reloj: se corrige en «Edición completa».')


def finalizar_primer_tiempo(partido, ahora=None):
    _relojexigir_en_vivo(partido)
    _con_reloj(partido, lambda r: reloj_futbol.finalizar_primer_tiempo(r, ahora or timezone.now()))
    partido.save()


def iniciar_segundo_tiempo(partido, ahora=None):
    _relojexigir_en_vivo(partido)
    _con_reloj(partido, lambda r: reloj_futbol.iniciar_segundo_tiempo(r, ahora or timezone.now()))
    partido.save()


def tiempo_adicional(partido, tiempo, delta):
    """Sube o baja un minuto el tiempo adicional que anunció el árbitro para el tiempo 1 o 2."""
    _relojexigir_en_vivo(partido)
    if tiempo not in (1, 2):
        raise ValidationError('Elige el tiempo (1 o 2).')
    _con_reloj(partido, lambda r: reloj_futbol.con_adicional(r, tiempo, r[f'adicional_{tiempo}t'] + delta))
    partido.save()
