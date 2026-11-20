"""Lo que no depende de nadie más: los géneros, los países, los ciclos y las disciplinas (deportes)."""

from django.db import models


class Genero(models.TextChoices):
    MASCULINO = 'masculino', 'Masculino'
    FEMENINO = 'femenino', 'Femenino'
    MIXTO = 'mixto', 'Mixto'


class Pais(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    bandera_url = models.URLField(blank=True)
    abreviatura = models.CharField(
        max_length=4, blank=True,
        help_text='Opcional, a mano: 3 letras (ESP, BEL…). En el celular las tablas de grupo la muestran junto a la bandera en lugar del nombre.',
    )

    class Meta:
        verbose_name = 'país'
        verbose_name_plural = 'países'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        self.abreviatura = (self.abreviatura or '').strip().upper()  # siempre en mayúsculas y sin espacios
        super().save(*args, **kwargs)


class Ciclo(models.Model):
    nombre = models.CharField(max_length=40, unique=True)
    numero_orden = models.PositiveSmallIntegerField(unique=True)

    class Meta:
        ordering = ['numero_orden']

    def __str__(self):
        return self.nombre


class Disciplina(models.Model):
    """El deporte. `tipo` decide la forma del JSON `Partido.detalle`."""

    class Tipo(models.TextChoices):
        FUTBOL = 'futbol', 'Fútbol'
        VOLEY = 'voley', 'Vóley'

    nombre = models.CharField(max_length=80, unique=True)
    tipo = models.CharField(max_length=20, choices=Tipo)

    class Meta:
        ordering = ['nombre']

    def __str__(self):
        return self.nombre
