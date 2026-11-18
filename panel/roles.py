"""Los tres accesos del sistema.

- Administrador: superusuario. Entra al admin de Django y puede todo, también lo de la Mesa.
- Mesa de Control: grupo «Mesa de Control». Verifica plantillas y lleva el partido (marcador, alineación).
- Capitán: grupo «Capitanes» y al menos un `Capitan` (el equipo que representa).

Mesa y Capitanes no son `is_staff`: no entran al admin ni a la API de DRF, que sigue cerrada por defecto.
Todo lo que pueden hacer pasa por las vistas del panel, que comprueban el rol con `rol_requerido`.
"""

from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied

ADMINISTRADOR = 'administrador'
MESA = 'mesa'
CAPITAN = 'capitan'

GRUPO_MESA = 'Mesa de Control'
GRUPO_CAPITANES = 'Capitanes'

NOMBRE = {ADMINISTRADOR: 'Administrador', MESA: 'Mesa de Control', CAPITAN: 'Capitán'}


def rol_de(usuario):
    """El rol del usuario, o None si no tiene ninguno (sesión cerrada, inactivo o sin grupo)."""
    if not usuario.is_authenticated or not usuario.is_active:
        return None
    if usuario.is_superuser:
        return ADMINISTRADOR
    grupos = set(usuario.groups.values_list('name', flat=True))
    if GRUPO_MESA in grupos:
        return MESA
    if GRUPO_CAPITANES in grupos:
        return CAPITAN
    return None


def rol_requerido(*permitidos):
    """Deja pasar solo a esos roles. El Administrador pasa siempre. Sin sesión va al login; con otro rol, 403."""

    def decorador(vista):
        @wraps(vista)
        def envuelta(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            rol = rol_de(request.user)
            if rol != ADMINISTRADOR and rol not in permitidos:
                raise PermissionDenied
            request.rol = rol
            return vista(request, *args, **kwargs)

        return envuelta

    return decorador
