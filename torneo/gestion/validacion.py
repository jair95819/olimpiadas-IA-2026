"""Validación de los jugadores por escaneo de su DNI o código de estudiante, y la validación de la alineación de cada equipo."""

import re
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .. import detalle as dj
from ..models import Alineacion, Jugador, Partido, VerificacionAlineacion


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
