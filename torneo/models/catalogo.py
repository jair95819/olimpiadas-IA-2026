"""Lo que no depende de nadie más: los géneros, los países, los ciclos y las disciplinas (deportes)."""

from django.contrib.staticfiles import finders
from django.core.exceptions import ValidationError
from django.db import models
from django.templatetags.static import static


class Genero(models.TextChoices):
    MASCULINO = 'masculino', 'Masculino'
    FEMENINO = 'femenino', 'Femenino'
    MIXTO = 'mixto', 'Mixto'


class Pais(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    bandera = models.CharField(
        max_length=100, blank=True,
        help_text='Archivo de la bandera, como banderas/peru.webp. Los archivos viven en frontend/public/banderas/ (ver frontend/assets/README.md); sin bandera se ven las tres primeras letras.',
    )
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

    @property
    def bandera_url(self):
        """La dirección de la bandera para las pantallas de Django («» si el país no tiene); el Livescore arma la suya desde `bandera`."""
        return static(self.bandera) if self.bandera else ''

    def clean(self):
        super().clean()
        self.bandera = (self.bandera or '').strip()
        if self.bandera and not finders.find(self.bandera):
            raise ValidationError({'bandera': f'No existe el archivo «{self.bandera}» en banderas/: revisa el nombre.'})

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
