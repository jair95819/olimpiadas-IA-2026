from django.conf import settings
from django.db import models

from torneo.models import Equipo


class Capitan(models.Model):
    """Un usuario que representa a un equipo (país en un deporte y categoría).

    Un usuario puede capitanear varios equipos (por ejemplo, el masculino y el femenino de su ciclo);
    un equipo puede tener más de un capitán (titular y suplente).
    """

    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='capitanias')
    equipo = models.ForeignKey(Equipo, on_delete=models.CASCADE, related_name='capitanes')

    class Meta:
        verbose_name = 'capitán'
        verbose_name_plural = 'capitanes'
        ordering = ['equipo', 'usuario']
        constraints = [
            models.UniqueConstraint(fields=['usuario', 'equipo'], name='capitan_unico_por_equipo'),
        ]

    def __str__(self):
        return f'{self.usuario} · {self.equipo}'
