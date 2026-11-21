"""Entrar con el usuario o con el correo."""

from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend


class UsuarioOCorreoBackend(ModelBackend):
    """Igual que el de Django, pero si lo escrito no es un usuario y lleva «@», se busca por correo (sin distinguir mayúsculas).

    El usuario manda: un nombre de usuario con «@» sigue entrando como usuario. Si el correo lo comparten varios usuarios no
    hay a quién elegir y no entra nadie: se entra con el usuario.
    """

    def authenticate(self, request, username=None, password=None, **kwargs):
        usuario = super().authenticate(request, username=username, password=password, **kwargs)
        if usuario is not None or not username or '@' not in username:
            return usuario
        coinciden = list(get_user_model().objects.filter(email__iexact=username.strip())[:2])
        if len(coinciden) != 1:
            return None
        return super().authenticate(request, username=coinciden[0].get_username(), password=password, **kwargs)
