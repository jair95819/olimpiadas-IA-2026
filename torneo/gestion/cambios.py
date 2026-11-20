"""Los cambios que envían los capitanes: la Mesa los registra como incidencia del partido o los descarta."""

from django.core.exceptions import ValidationError
from django.db import transaction

from ..models import CambioEnviado, Partido
from .incidencias import agregar_incidencia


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
