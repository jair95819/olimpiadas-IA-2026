"""A dónde vuelve una pantalla después de un envío: solo a rutas propias (un `next` de otro sitio se ignora)."""

from django.utils.http import url_has_allowed_host_and_scheme


def siguiente(request, defecto):
    """El `next` del formulario si es una ruta de este mismo sitio; si no (o si falta), `defecto`."""
    destino = request.POST.get('next', '')
    if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        return destino
    return defecto
