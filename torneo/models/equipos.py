"""Los equipos (un país por categoría) y sus jugadores, con lo que los deja fuera de las alineaciones (lesión, sanción)."""

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, RegexValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone

from .catalogo import Ciclo, Disciplina, Genero, Pais


class Equipo(models.Model):
    """Equipo de un país en un deporte y categoría, formado por un ciclo.

    Un país puede tener un equipo masculino y uno femenino por deporte, o uno mixto.
    """

    disciplina = models.ForeignKey(Disciplina, on_delete=models.PROTECT, related_name='equipos')
    genero = models.CharField(max_length=10, choices=Genero)
    pais = models.ForeignKey(Pais, on_delete=models.PROTECT, related_name='equipos')
    ciclo = models.ForeignKey(Ciclo, on_delete=models.PROTECT, related_name='equipos')

    class Meta:
        ordering = ['disciplina', 'genero', 'pais']
        constraints = [
            models.UniqueConstraint(fields=['disciplina', 'genero', 'pais'], name='equipo_unico_pais_por_categoria'),
            models.UniqueConstraint(fields=['disciplina', 'genero', 'ciclo'], name='equipo_unico_ciclo_por_categoria'),
        ]

    def __str__(self):
        return f'{self.pais} ({self.ciclo}) · {self.disciplina} {self.get_genero_display().lower()}'


class MotivoInhabilitacion(models.TextChoices):
    """Por qué la Mesa o el árbitro deja fuera a un jugador: la lesión que ya conocía su capitán y las sanciones de los partidos
    (tarjeta roja, y en vóley la expulsión del set y la descalificación del partido)."""

    LESION = 'lesion', 'Lesión'
    ROJA = 'roja', 'Tarjeta roja'
    EXPULSION = 'expulsion', 'Expulsión'
    DESCALIFICACION = 'descalificacion', 'Descalificación'


class Jugador(models.Model):
    equipo = models.ForeignKey(Equipo, on_delete=models.CASCADE, related_name='jugadores')
    # Se copia de `equipo.ciclo` al guardar y debe coincidir con él.
    ciclo = models.ForeignKey(Ciclo, on_delete=models.PROTECT, related_name='jugadores', blank=True)
    nombre = models.CharField(max_length=120)
    dorsal = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MaxValueValidator(99)])
    dni = models.CharField(
        'DNI', max_length=8, null=True, blank=True,
        validators=[RegexValidator(r'^\d{8}$', 'El DNI tiene 8 dígitos.')],
    )
    codigo = models.CharField('código', max_length=20, null=True, blank=True)
    # Inhabilitado (por ejemplo, lesionado): sigue en el plantel pero no entra a ninguna alineación nueva.
    # Lo cambia el capitán de su equipo; la Mesa de Control lo ve.
    habilitado = models.BooleanField(default=True)
    # Inhabilitado por la Mesa de Control o el árbitro (lesión, sanción…), con su motivo y desde cuándo. Es independiente del de arriba: lo
    # pone y lo retira la Mesa, y el capitán no puede levantarlo. Mientras dure, el jugador no entra a ninguna alineación nueva.
    inhabilitado_por_mesa = models.BooleanField('inhabilitado por la Mesa', default=False)
    motivo_inhabilitacion = models.CharField('motivo', max_length=20, choices=MotivoInhabilitacion, blank=True)
    inhabilitado_desde = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name_plural = 'jugadores'
        ordering = ['equipo', 'dorsal', 'nombre']
        constraints = [
            # Un jugador inhabilitado por la Mesa siempre tiene motivo; uno que no lo está, no.
            models.CheckConstraint(
                condition=(Q(inhabilitado_por_mesa=True) & ~Q(motivo_inhabilitacion='')) | (Q(inhabilitado_por_mesa=False) & Q(motivo_inhabilitacion='')),
                name='jugador_motivo_si_inhabilitado_por_mesa',
            ),
            models.UniqueConstraint(
                fields=['equipo', 'dorsal'], condition=Q(dorsal__isnull=False),
                name='jugador_dorsal_unico_por_equipo',
            ),
            models.UniqueConstraint(
                fields=['equipo', 'dni'], condition=Q(dni__isnull=False),
                name='jugador_dni_unico_por_equipo',
            ),
            models.UniqueConstraint(
                fields=['equipo', 'codigo'], condition=Q(codigo__isnull=False),
                name='jugador_codigo_unico_por_equipo',
            ),
        ]

    def __str__(self):
        return f'{self.dorsal or "–"} {self.nombre}'

    @property
    def disponible(self):
        """Puede entrar a una alineación nueva: ni su capitán ni la Mesa lo dejaron fuera."""
        return self.habilitado and not self.inhabilitado_por_mesa

    @property
    def inhabilitacion(self):
        """Quién lo dejó fuera, para mostrarlo: «Jugador inhabilitado por la Mesa (Tarjeta roja)», «Jugador inhabilitado por su capitán» o ''.
        La de la Mesa manda: el capitán no la puede levantar."""
        if self.inhabilitado_por_mesa:
            return f'Jugador inhabilitado por la Mesa ({self.get_motivo_inhabilitacion_display()})'
        return '' if self.habilitado else 'Jugador inhabilitado por su capitán'

    def inhabilitar_por_mesa(self, motivo):
        """La Mesa (o el árbitro) deja fuera al jugador por `motivo` hasta que la retire. No toca lo que haya marcado su capitán."""
        if motivo not in MotivoInhabilitacion.values:
            raise ValidationError('Elige un motivo de la lista.')
        if self.inhabilitado_por_mesa:
            raise ValidationError(f'{self.nombre} ya está inhabilitado por la Mesa ({self.get_motivo_inhabilitacion_display()}).')
        self.inhabilitado_por_mesa = True
        self.motivo_inhabilitacion = motivo
        self.inhabilitado_desde = timezone.now()
        self.save(update_fields=['inhabilitado_por_mesa', 'motivo_inhabilitacion', 'inhabilitado_desde'])

    def retirar_inhabilitacion(self):
        """La inhabilitación de la Mesa terminó: el jugador vuelve a ser convocable (si su capitán no lo dejó fuera por su cuenta)."""
        if not self.inhabilitado_por_mesa:
            raise ValidationError(f'{self.nombre} no está inhabilitado por la Mesa.')
        self.inhabilitado_por_mesa = False
        self.motivo_inhabilitacion = ''
        self.inhabilitado_desde = None
        self.save(update_fields=['inhabilitado_por_mesa', 'motivo_inhabilitacion', 'inhabilitado_desde'])

    def clean(self):
        if self.ciclo_id and self.equipo_id and self.ciclo_id != self.equipo.ciclo_id:
            raise ValidationError({'ciclo': 'El ciclo del jugador debe ser el del equipo.'})

    def save(self, *args, **kwargs):
        self.dni = self.dni or None
        self.codigo = self.codigo or None
        if self.ciclo_id is None:
            self.ciclo_id = self.equipo.ciclo_id
        self.clean()
        super().save(*args, **kwargs)
