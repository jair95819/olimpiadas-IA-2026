from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, RegexValidator
from django.db import models
from django.db.models import F, Q

from . import detalle as detalle_json
from . import reglas


class Genero(models.TextChoices):
    MASCULINO = 'masculino', 'Masculino'
    FEMENINO = 'femenino', 'Femenino'
    MIXTO = 'mixto', 'Mixto'


class Pais(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    bandera_url = models.URLField(blank=True)

    class Meta:
        verbose_name = 'país'
        verbose_name_plural = 'países'
        ordering = ['nombre']

    def __str__(self):
        return self.nombre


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

    class Meta:
        verbose_name_plural = 'jugadores'
        ordering = ['equipo', 'dorsal', 'nombre']
        constraints = [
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


class FaseGrupo(models.Model):
    class Tipo(models.TextChoices):
        GRUPO = 'grupo', 'Grupo'
        ELIMINATORIA = 'eliminatoria', 'Eliminatoria'

    disciplina = models.ForeignKey(Disciplina, on_delete=models.PROTECT, related_name='fases')
    genero = models.CharField(max_length=10, choices=Genero)
    nombre = models.CharField(max_length=60)  # «Grupo A», «Cuartos», «Final»
    tipo = models.CharField(max_length=20, choices=Tipo)

    class Meta:
        verbose_name = 'fase / grupo'
        verbose_name_plural = 'fases / grupos'
        ordering = ['disciplina', 'genero', 'tipo', 'nombre']
        constraints = [
            models.UniqueConstraint(fields=['disciplina', 'genero', 'nombre'], name='fase_unica_por_categoria'),
        ]

    def __str__(self):
        return f'{self.nombre} · {self.disciplina} {self.get_genero_display().lower()}'


class Partido(models.Model):
    class Estado(models.TextChoices):
        PROGRAMADO = 'programado', 'Programado'
        EN_VIVO = 'en_vivo', 'En vivo'
        FINALIZADO = 'finalizado', 'Finalizado'

    fase_grupo = models.ForeignKey(FaseGrupo, on_delete=models.PROTECT, related_name='partidos')
    # Sin equipo = «por definir»: una semifinal o final que ya tiene hora y sede pero aún no sabe quién juega.
    # Un partido solo puede empezar (en vivo o finalizado) con sus dos equipos.
    equipo_a = models.ForeignKey(
        Equipo, on_delete=models.PROTECT, related_name='partidos_como_a', verbose_name='equipo A (local)',
        null=True, blank=True,
    )
    equipo_b = models.ForeignKey(
        Equipo, on_delete=models.PROTECT, related_name='partidos_como_b', verbose_name='equipo B (visita)',
        null=True, blank=True,
    )
    # Null mientras no termina, o al terminar en empate. Se completa solo al finalizar si el resultado decide.
    ganador = models.ForeignKey(
        Equipo, on_delete=models.PROTECT, related_name='partidos_ganados', null=True, blank=True,
    )
    fecha_hora = models.DateTimeField()
    # Dónde se juega («Cancha de fútbol», «Coliseo»); texto libre, vacío mientras no se decide.
    sede = models.CharField(max_length=120, blank=True)
    estado = models.CharField(max_length=20, choices=Estado, default=Estado.PROGRAMADO)
    # Fuente de verdad del Livescore. Forma según el deporte (ver torneo/detalle.py),
    # o {"walkover": "A"|"B" (el que gana), "notas_arbitro": "..."} si hubo walkover. Vacío = plantilla del deporte.
    detalle = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ['fecha_hora']
        indexes = [
            models.Index(fields=['estado', 'fecha_hora']),
            models.Index(fields=['fase_grupo', 'fecha_hora']),
        ]
        constraints = [
            models.CheckConstraint(condition=~Q(equipo_a=F('equipo_b')), name='partido_equipos_distintos'),
            models.CheckConstraint(
                condition=Q(ganador__isnull=True) | Q(ganador=F('equipo_a')) | Q(ganador=F('equipo_b')),
                name='partido_ganador_es_participante',
            ),
        ]

    def __str__(self):
        a = self.equipo_a.pais if self.equipo_a_id else 'Por definir'
        b = self.equipo_b.pais if self.equipo_b_id else 'Por definir'
        return f'{a} vs {b} · {self.fase_grupo}'

    @property
    def tiene_equipos(self):
        return bool(self.equipo_a_id and self.equipo_b_id)

    @property
    def tipo_deporte(self):
        return self.fase_grupo.disciplina.tipo

    def _equipo_del_lado(self, lado):
        return self.equipo_a if lado == 'A' else self.equipo_b

    def _validar_reglas_del_deporte(self, fase, errores):
        tipo, finalizado = self.tipo_deporte, self.estado == self.Estado.FINALIZADO
        if tipo == 'voley':
            try:
                r = reglas.resumen_voley(self.detalle['parciales'], fase.tipo)
            except ValidationError as e:
                errores['detalle'] = e.messages
                return
            for clave in ('sets_a', 'sets_b', 'set_actual'):
                if self.detalle[clave] != r[clave]:
                    errores['detalle'] = f'«{clave}» es {self.detalle[clave]} pero los parciales dan {r[clave]}.'
                    return
            if finalizado and not r['terminado']:
                errores['estado'] = 'Un partido de vóley no termina hasta que un equipo gane 2 sets.'
            self._validar_jugadores_de_incidencias(errores)
        elif tipo == 'futbol':
            self._validar_jugadores_de_incidencias(errores)
            if finalizado and fase.tipo == FaseGrupo.Tipo.ELIMINATORIA:
                if detalle_json.lado_ganador(tipo, self.detalle) is None and not self.ganador_id:
                    errores['estado'] = 'En eliminatoria no hay empate: registra el ganador por penales.'

    def _validar_jugadores_de_incidencias(self, errores):
        """Cada jugador que nombra una incidencia (en un cambio, el que sale y el que entra) debe estar
        en la alineación del equipo de esa incidencia."""
        if not detalle_json.jugadores_en_incidencias(self.detalle):
            return
        convocados = dict(self.alineacion.values_list('jugador_id', 'jugador__equipo_id')) if self.pk else {}
        for i in self.detalle['incidencias']:
            equipo = self._equipo_del_lado(i['equipo'])
            if equipo is None:
                errores['detalle'] = f'La incidencia nombra a un jugador, pero el equipo {i["equipo"]} aún no está definido.'
                return
            equipo_id = equipo.id
            if any(convocados.get(i[clave]) != equipo_id for clave in detalle_json.CLAVES_DE_JUGADOR if clave in i):
                cuando = f'del minuto {i["minuto"]}' if 'minuto' in i else f'del set {i["set"]} ({i["puntos_a"]}-{i["puntos_b"]})'
                errores['detalle'] = (
                    f'La incidencia {cuando} nombra a un jugador que no está en la alineación del equipo {i["equipo"]}.'
                )
                return

    def clean(self):
        errores = {}
        if not self.fase_grupo_id:
            return
        fase = self.fase_grupo

        for campo in ('equipo_a', 'equipo_b'):
            if getattr(self, f'{campo}_id'):
                equipo = getattr(self, campo)
                if equipo.disciplina_id != fase.disciplina_id or equipo.genero != fase.genero:
                    errores[campo] = 'El equipo no pertenece a la disciplina y categoría de la fase.'

        if self.estado != self.Estado.PROGRAMADO and not self.tiene_equipos:
            errores['estado'] = 'Un partido necesita sus dos equipos para empezar. Mientras tanto queda programado.'

        detalle_valido = False
        if self.detalle:
            try:
                detalle_json.validar_detalle(self.tipo_deporte, self.detalle)
            except ValidationError as e:
                errores['detalle'] = e.messages
            else:
                detalle_valido = True
                if detalle_json.es_walkover(self.detalle) and self.estado != self.Estado.FINALIZADO:
                    errores['detalle'] = 'Un walkover solo se registra en un partido finalizado.'
                    detalle_valido = False
                elif not detalle_json.es_walkover(self.detalle):
                    self._validar_reglas_del_deporte(fase, errores)
                    detalle_valido = 'detalle' not in errores

        if self.ganador_id:
            if self.estado != self.Estado.FINALIZADO:
                errores['ganador'] = 'Solo un partido finalizado puede tener ganador.'
            elif detalle_valido and self.tiene_equipos and not errores.get('equipo_a') and not errores.get('equipo_b'):
                lado = detalle_json.lado_ganador(self.tipo_deporte, self.detalle)
                # Si el resultado decide, el ganador no puede contradecirlo; en empate
                # queda libre (por ejemplo, definición por penales).
                if lado and self.ganador_id != self._equipo_del_lado(lado).id:
                    errores['ganador'] = 'El ganador contradice el resultado del detalle.'

        if errores:
            raise ValidationError(errores)

    def save(self, *args, **kwargs):
        if not self.detalle:
            self.detalle = detalle_json.plantilla(self.tipo_deporte)
        self.clean()
        update_fields = kwargs.get('update_fields')
        if self.estado == self.Estado.FINALIZADO and self.ganador_id is None:
            lado = detalle_json.lado_ganador(self.tipo_deporte, self.detalle)
            if lado:
                self.ganador = self._equipo_del_lado(lado)
                if update_fields is not None:
                    kwargs['update_fields'] = {*update_fields, 'ganador'}
        if update_fields is not None:
            kwargs['update_fields'] = {*kwargs['update_fields'], 'detalle'}
        super().save(*args, **kwargs)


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
        if self._state.adding and not self.jugador.habilitado:
            raise ValidationError({'jugador': f'{self.jugador.nombre} está inhabilitado y no puede ser convocado.'})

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
