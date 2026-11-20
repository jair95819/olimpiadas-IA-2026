"""`Partido`: sus restricciones, `clean()` y `save()` (categoría, walkover, ganador, tarjeta roja) y las reglas de un partido."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from .. import detalle as dj
from ..models import Disciplina, FaseGrupo, Partido
from .base import crear_equipo, FUTBOL, WALKOVER


class PartidoTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a = crear_equipo(self.futbol, 1)
        self.b = crear_equipo(self.futbol, 2)

    def partido(self, **kwargs):
        datos = dict(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        return Partido(**{**datos, **kwargs})

    # -- restricciones en la base de datos (bulk_create se salta save/clean)
    def test_bd_rechaza_partido_contra_si_mismo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Partido.objects.bulk_create([self.partido(equipo_b=self.a)])

    def test_bd_rechaza_ganador_ajeno(self):
        tercero = crear_equipo(self.futbol, 3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Partido.objects.bulk_create([self.partido(ganador=tercero, estado='finalizado')])

    # -- reglas del modelo
    def test_detalle_vacio_se_llena_con_plantilla(self):
        p = self.partido()
        p.save()
        self.assertEqual(p.detalle, dj.plantilla('futbol'))

    def test_equipo_de_otra_categoria_rechazado(self):
        femenino = crear_equipo(self.futbol, 4, genero='femenino')
        with self.assertRaises(ValidationError):
            self.partido(equipo_b=femenino).full_clean()

    def test_equipo_de_otra_disciplina_rechazado(self):
        ajeno = crear_equipo(self.voley, 5)
        with self.assertRaises(ValidationError):
            self.partido(equipo_b=ajeno).full_clean()

    def test_save_rechaza_detalle_invalido(self):
        with self.assertRaises(ValidationError):
            self.partido(detalle={'goles_a': 'x'}).save()

    def test_ganador_solo_si_finalizado(self):
        with self.assertRaises(ValidationError):
            self.partido(ganador=self.a, estado='en_vivo').save()

    def test_finalizado_completa_ganador_desde_el_detalle(self):
        p = self.partido(estado='finalizado', detalle=FUTBOL)
        p.save()
        self.assertEqual(p.ganador, self.a)

    def test_empate_finalizado_queda_sin_ganador(self):
        p = self.partido(estado='finalizado', detalle={**FUTBOL, 'goles_b': 2})
        p.save()
        self.assertIsNone(p.ganador)

    def test_empate_admite_ganador_por_penales(self):
        p = self.partido(estado='finalizado', detalle={**FUTBOL, 'goles_b': 2}, ganador=self.b)
        p.save()
        self.assertEqual(p.ganador, self.b)

    def test_ganador_no_puede_contradecir_el_resultado(self):
        with self.assertRaises(ValidationError):
            self.partido(estado='finalizado', detalle=FUTBOL, ganador=self.b).save()

    def test_walkover_gana_el_indicado(self):
        p = self.partido(estado='finalizado', detalle=WALKOVER)  # gana B
        p.save()
        self.assertEqual(p.ganador, self.b)

    def test_walkover_solo_finalizado(self):
        with self.assertRaises(ValidationError):
            self.partido(estado='programado', detalle=WALKOVER).save()

    def test_walkover_ganador_contradictorio(self):
        with self.assertRaises(ValidationError):
            self.partido(estado='finalizado', detalle=WALKOVER, ganador=self.a).save()

    # -- sede y equipos por definir
    def test_sede_es_opcional_y_se_guarda(self):
        p = self.partido()
        p.save()
        self.assertEqual(p.sede, '')
        p.sede = 'Coliseo'
        p.save()
        p.refresh_from_db()
        self.assertEqual(p.sede, 'Coliseo')

    def test_programado_puede_no_tener_equipos(self):
        p = self.partido(equipo_a=None, equipo_b=None, sede='Cancha principal')
        p.save()  # una final con hora y sede que aún no sabe quién juega
        self.assertFalse(p.tiene_equipos)
        self.assertEqual(p.detalle, dj.plantilla('futbol'))
        self.assertEqual(str(p), 'Por definir vs Por definir · Grupo A · Fútbol masculino')

    def test_programado_con_un_solo_equipo(self):
        p = self.partido(equipo_b=None)
        p.save()
        self.assertEqual(str(p), f'{self.a.pais} vs Por definir · Grupo A · Fútbol masculino')

    def test_no_empieza_ni_termina_sin_los_dos_equipos(self):
        for estado in ('en_vivo', 'finalizado'):
            for faltante in ('equipo_a', 'equipo_b'):
                with self.subTest(estado=estado, faltante=faltante), self.assertRaises(ValidationError) as e:
                    self.partido(estado=estado, **{faltante: None}).save()
                self.assertIn('estado', e.exception.message_dict)

    def test_ganador_sin_equipos_rechazado(self):
        with self.assertRaises(ValidationError):
            self.partido(equipo_a=None, equipo_b=None, estado='finalizado', ganador=self.a, detalle=WALKOVER).save()

    def test_incidencia_con_jugador_exige_el_equipo(self):
        d = {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'jugador': 1}]}
        with self.assertRaises(ValidationError):
            self.partido(equipo_a=None, equipo_b=None, detalle=d).save()

    def test_bd_admite_equipos_nulos_pero_no_equipos_iguales(self):
        Partido.objects.bulk_create([self.partido(equipo_a=None, equipo_b=None)])  # NULL no viola «equipos distintos»
        with self.assertRaises(IntegrityError), transaction.atomic():
            Partido.objects.bulk_create([self.partido(equipo_b=self.a)])


class ReglasPartidoTests(TestCase):
    def test_futbol_eliminatoria_exige_ganador_por_penales(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        a, b = crear_equipo(futbol, 1, 'femenino'), crear_equipo(futbol, 2, 'femenino')
        empate = {'goles_a': 1, 'goles_b': 1, 'incidencias': []}

        def partido(fase, **kw):
            return Partido(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(),
                           estado='finalizado', detalle=empate, **kw)
        final = FaseGrupo.objects.create(disciplina=futbol, genero='femenino', nombre='Final', tipo='eliminatoria')
        grupo = FaseGrupo.objects.create(disciplina=futbol, genero='femenino', nombre='Grupo', tipo='grupo')
        with self.assertRaises(ValidationError):
            partido(final).save()
        partido(final, ganador=b).save()  # ganó por penales
        partido(grupo).save()  # en grupos el empate vale


    def test_voley_detalle_debe_coincidir_con_parciales(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Grupo', tipo='grupo')
        a, b = crear_equipo(voley, 1, 'mixto'), crear_equipo(voley, 2, 'mixto')
        d = {'set_actual': 2, 'sets_a': 1, 'sets_b': 0, 'parciales': [{'set': 1, 'puntos_a': 20, 'puntos_b': 5}], 'incidencias': []}
        Partido(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), detalle=d).save()
        with self.assertRaises(ValidationError):
            Partido(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(),
                    detalle={**d, 'sets_a': 0}).save()
