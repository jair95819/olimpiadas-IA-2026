"""Las fases (grupos y eliminatoria) y los partidos, con su detalle en JSON como fuente de verdad del Livescore y las reglas que lo validan."""

from collections import Counter

from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from .. import detalle as detalle_json
from .. import reglas
from .catalogo import Disciplina, Genero
from .equipos import Equipo, Jugador, MotivoInhabilitacion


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

    @staticmethod
    def _rojas_vigentes(detalle):
        """{id del jugador: cuántas tarjetas rojas vigentes (no anuladas) lleva} en el detalle de un partido de fútbol."""
        if not detalle or detalle_json.es_walkover(detalle):
            return Counter()
        return Counter(
            i['jugador'] for i in detalle.get('incidencias', ())
            if i.get('tipo') == 'ROJA' and not i.get('anulada') and 'jugador' in i
        )

    def _jugadores_con_roja_nueva(self):
        """Los jugadores a los que este guardado les suma una tarjeta roja respecto de lo que ya había en la base. Solo fútbol: en vóley la roja
        es una penalización de punto, no una sanción de partidos."""
        if self.tipo_deporte != 'futbol':
            return []
        ahora = self._rojas_vigentes(self.detalle)
        if not ahora:
            return []
        antes = Counter()
        if not self._state.adding:
            antes = self._rojas_vigentes(Partido.objects.filter(pk=self.pk).values_list('detalle', flat=True).first())
        return [jugador_id for jugador_id, n in ahora.items() if n > antes[jugador_id]]

    def save(self, *args, **kwargs):
        if not self.detalle:
            self.detalle = detalle_json.plantilla(self.tipo_deporte)
        self.clean()
        con_roja = self._jugadores_con_roja_nueva()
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
        # Una tarjeta roja deja al jugador inhabilitado por la Mesa (motivo «Tarjeta roja») hasta que la Mesa retire la sanción a mano, cuando
        # la cumpla. Si ya estaba inhabilitado por la Mesa (por lo que sea) se queda como estaba. Las que quedaron aplicadas se guardan en
        # `sanciones_aplicadas` para que la pantalla avise.
        self.sanciones_aplicadas = []
        for jugador in Jugador.objects.filter(pk__in=con_roja).select_related('equipo__pais'):
            if not jugador.inhabilitado_por_mesa:
                jugador.inhabilitar_por_mesa(MotivoInhabilitacion.ROJA)
                self.sanciones_aplicadas.append(jugador)
