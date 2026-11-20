"""Quién juega cada partido: la alineación (con su validación por escaneo), su verificación por equipo y los cambios que envía el capitán."""

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from .equipos import Equipo, Jugador
from .partidos import Partido


class Alineacion(models.Model):
    """Jugador convocado a un partido, como titular o suplente.

    Las incidencias del `Partido.detalle` (goles, tarjetas, cambios…) nombran a jugadores de esta lista.
    """

    partido = models.ForeignKey(Partido, on_delete=models.CASCADE, related_name='alineacion')
    # PROTECT: un jugador que ya jugó un partido no se borra sin que alguien lo decida.
    jugador = models.ForeignKey(Jugador, on_delete=models.PROTECT, related_name='alineaciones')
    titular = models.BooleanField(default=True)
    # La Mesa de Control valida al jugador escaneando su DNI o su código de estudiante (que deben coincidir con los de su
    # ficha). Validado, ya no se puede cambiar ni quitar de la alineación; si todos los de un equipo están validados, la
    # alineación queda validada (`VerificacionAlineacion`) y lista para jugar.
    validado_en = models.DateTimeField(null=True, blank=True)
    validado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )

    class Meta:
        verbose_name = 'alineación'
        verbose_name_plural = 'alineaciones'
        ordering = ['partido', '-titular', 'jugador__dorsal', 'jugador__nombre']
        constraints = [
            models.UniqueConstraint(fields=['partido', 'jugador'], name='alineacion_unica_por_partido'),
        ]

    def __str__(self):
        return f'{self.jugador} · {"titular" if self.titular else "suplente"} · {self.partido}'

    @property
    def validado(self):
        return self.validado_en is not None

    def clean(self):
        if not (self.partido_id and self.jugador_id):
            return
        if self.jugador.equipo_id not in (self.partido.equipo_a_id, self.partido.equipo_b_id):
            raise ValidationError({'jugador': 'El jugador no pertenece a ninguno de los equipos del partido.'})
        if VerificacionAlineacion.objects.filter(partido_id=self.partido_id, equipo_id=self.jugador.equipo_id).exists():
            raise ValidationError('La alineación de este equipo ya está verificada: la Mesa de Control debe quitar la verificación para cambiarla.')
        # Un jugador inhabilitado no entra a una alineación nueva; si ya estaba convocado y se lesiona, sigue.
        if self._state.adding and not self.jugador.disponible:
            raise ValidationError({'jugador': f'{self.jugador.nombre} está inhabilitado y no puede ser convocado. {self.jugador.inhabilitacion}.'})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)


class VerificacionAlineacion(models.Model):
    """La alineación de un equipo en un partido está validada: todos sus jugadores pasaron el escaneo de la Mesa de
    Control (cada equipo se valida por separado) y queda lista para jugar. Se crea sola al validar al último jugador.

    Validada, esa alineación no se puede cambiar, ni por el capitán, hasta que la Mesa la reabra o le quite la
    validación a un jugador.
    """

    partido = models.ForeignKey(Partido, on_delete=models.CASCADE, related_name='verificaciones')
    equipo = models.ForeignKey(Equipo, on_delete=models.CASCADE, related_name='verificaciones')
    verificada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    verificada_en = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = 'alineación validada'
        verbose_name_plural = 'alineaciones validadas'
        ordering = ['partido', 'equipo']
        constraints = [
            models.UniqueConstraint(fields=['partido', 'equipo'], name='verificacion_unica_por_partido_y_equipo'),
        ]

    def __str__(self):
        return f'{self.equipo.pais} validada · {self.partido}'

    def clean(self):
        if self.partido_id and self.equipo_id and self.equipo_id not in (self.partido.equipo_a_id, self.partido.equipo_b_id):
            raise ValidationError({'equipo': 'El equipo no juega este partido.'})

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)


class CambioEnviado(models.Model):
    """Un cambio de jugador que el capitán envía durante el partido. La Mesa de Control es notificada (queda
    `pendiente`) y lo registra como incidencia con su minuto o lo descarta."""

    class Estado(models.TextChoices):
        PENDIENTE = 'pendiente', 'Pendiente'
        REGISTRADO = 'registrado', 'Registrado'
        DESCARTADO = 'descartado', 'Descartado'

    partido = models.ForeignKey(Partido, on_delete=models.CASCADE, related_name='cambios_enviados')
    equipo = models.ForeignKey(Equipo, on_delete=models.CASCADE, related_name='cambios_enviados')
    sale = models.ForeignKey(Jugador, on_delete=models.PROTECT, related_name='+')
    entra = models.ForeignKey(Jugador, on_delete=models.PROTECT, related_name='+')
    enviado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='+',
    )
    enviado_en = models.DateTimeField(auto_now_add=True)
    estado = models.CharField(max_length=20, choices=Estado, default=Estado.PENDIENTE)

    class Meta:
        verbose_name = 'cambio enviado'
        verbose_name_plural = 'cambios enviados'
        ordering = ['enviado_en']
        indexes = [models.Index(fields=['estado', 'enviado_en'])]

    def __str__(self):
        return f'{self.equipo.pais}: sale {self.sale.nombre}, entra {self.entra.nombre}'

    def clean(self):
        if not (self.partido_id and self.equipo_id and self.sale_id and self.entra_id):
            return
        if self.equipo_id not in (self.partido.equipo_a_id, self.partido.equipo_b_id):
            raise ValidationError({'equipo': 'El equipo no juega este partido.'})
        if self.sale_id == self.entra_id:
            raise ValidationError('El que sale y el que entra deben ser distintos.')
        if self.sale.equipo_id != self.equipo_id or self.entra.equipo_id != self.equipo_id:
            raise ValidationError('Los dos jugadores deben ser del equipo que hace el cambio.')
        convocados = set(self.partido.alineacion.filter(jugador__equipo_id=self.equipo_id).values_list('jugador_id', flat=True))
        if not {self.sale_id, self.entra_id} <= convocados:
            raise ValidationError('Los dos jugadores deben estar en la alineación del partido.')

    def save(self, *args, **kwargs):
        self.clean()
        super().save(*args, **kwargs)
