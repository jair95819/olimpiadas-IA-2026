from django.utils.functional import SimpleLazyObject

from torneo.models import CambioEnviado

from . import roles


def rol(request):
    """`rol` y `rol_nombre` para las plantillas, y `cambios_pendientes` (los que esperan a la Mesa).
    Perezosos: solo consultan la base si la plantilla los usa."""
    actual = SimpleLazyObject(lambda: roles.rol_de(request.user))
    return {
        'rol': actual,
        'rol_nombre': SimpleLazyObject(lambda: roles.NOMBRE.get(actual, '')),
        'cambios_pendientes': SimpleLazyObject(lambda: CambioEnviado.objects.filter(estado=CambioEnviado.Estado.PENDIENTE).count()),
    }
