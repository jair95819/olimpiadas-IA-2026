"""Puntos, sets y tiempos muertos de vóley (`torneo/gestion/voley.py`)."""

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from .. import gestion
from ..models import Disciplina, FaseGrupo, Jugador, Partido
from .base import crear_equipo


class VoleyTests(TestCase):
    def setUp(self):
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        self.fase = FaseGrupo.objects.create(disciplina=self.voley, genero='mixto', nombre='Todos contra todos', tipo='grupo')
        self.a, self.b = crear_equipo(self.voley, 1, 'mixto'), crear_equipo(self.voley, 2, 'mixto')
        self.a1, self.a2 = (Jugador.objects.create(equipo=self.a, nombre=f'A{n}', dorsal=n) for n in (1, 2))
        self.p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(), estado='en_vivo')

    def releer(self):
        return Partido.objects.get(pk=self.p.pk)

    def puntos(self, lado, n):
        for _ in range(n):
            gestion.punto_voley(self.releer(), lado, 1)

    def test_los_puntos_van_al_set_en_juego(self):
        self.puntos('A', 3)
        self.puntos('B', 2)
        d = self.releer().detalle
        self.assertEqual(d['parciales'], [{'set': 1, 'puntos_a': 3, 'puntos_b': 2}])
        self.assertEqual((d['set_actual'], d['sets_a'], d['sets_b']), (1, 0, 0))

    def test_al_completar_un_set_empieza_el_siguiente(self):
        self.puntos('A', 20)  # en grupos el set es a 20
        d = self.releer().detalle
        self.assertEqual((d['sets_a'], d['set_actual']), (1, 2))
        self.puntos('B', 1)
        self.assertEqual(self.releer().detalle['parciales'][1], {'set': 2, 'puntos_a': 0, 'puntos_b': 1})

    def test_se_gana_con_dos_de_ventaja(self):
        self.puntos('B', 19)
        self.puntos('A', 20)  # 20-19: no alcanza
        self.assertEqual(self.releer().detalle['sets_a'], 0)
        self.puntos('A', 1)  # 21-19
        self.assertEqual(self.releer().detalle['sets_a'], 1)

    def test_el_partido_termina_con_dos_sets_y_no_se_siguen_sumando_puntos(self):
        self.puntos('A', 20)
        self.puntos('A', 20)
        d = self.releer().detalle
        self.assertEqual((d['sets_a'], d['sets_b'], d['set_actual']), (2, 0, 2))
        with self.assertRaisesMessage(ValidationError, 'ya terminó'):
            gestion.punto_voley(self.releer(), 'B', 1)
        gestion.finalizar(self.releer())
        self.assertEqual(self.releer().ganador_id, self.a.id)

    def test_el_tercer_set_es_a_15(self):
        self.puntos('A', 20)
        self.puntos('B', 20)
        self.puntos('A', 15)
        d = self.releer().detalle
        self.assertEqual((d['sets_a'], d['sets_b'], d['parciales'][2]), (2, 1, {'set': 3, 'puntos_a': 15, 'puntos_b': 0}))

    def test_en_eliminatoria_los_sets_son_a_25(self):
        semi = FaseGrupo.objects.create(disciplina=self.voley, genero='mixto', nombre='Semifinal', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=semi, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(), estado='en_vivo')
        for _ in range(24):
            gestion.punto_voley(Partido.objects.get(pk=p.pk), 'A', 1)
        self.assertEqual(Partido.objects.get(pk=p.pk).detalle['sets_a'], 0)
        gestion.punto_voley(Partido.objects.get(pk=p.pk), 'A', 1)
        self.assertEqual(Partido.objects.get(pk=p.pk).detalle['sets_a'], 1)

    def test_quitar_un_punto(self):
        self.puntos('A', 2)
        gestion.punto_voley(self.releer(), 'A', -1)
        self.assertEqual(self.releer().detalle['parciales'], [{'set': 1, 'puntos_a': 1, 'puntos_b': 0}])
        gestion.punto_voley(self.releer(), 'A', -1)
        self.assertEqual(self.releer().detalle['parciales'], [])  # un set sin puntos desaparece
        with self.assertRaises(ValidationError):
            gestion.punto_voley(self.releer(), 'A', -1)

    def test_quitar_el_punto_que_cerro_un_set_lo_reabre(self):
        self.puntos('A', 20)
        gestion.punto_voley(self.releer(), 'A', -1)
        d = self.releer().detalle
        self.assertEqual((d['sets_a'], d['set_actual'], d['parciales']), (0, 1, [{'set': 1, 'puntos_a': 19, 'puntos_b': 0}]))

    def test_no_se_quitan_puntos_a_quien_no_tiene(self):
        self.puntos('A', 3)
        with self.assertRaisesMessage(ValidationError, 'no tiene puntos'):
            gestion.punto_voley(self.releer(), 'B', -1)

    def test_las_incidencias_de_voley_toman_el_set_y_el_marcador_del_momento(self):
        self.puntos('A', 12)
        self.puntos('B', 9)
        gestion.agregar_incidencia(self.releer(), 'B', 'TIEMPO')
        gestion.agregar_incidencia(self.releer(), 'A', 'AMARILLA', jugador=None)
        i = self.releer().detalle['incidencias'][0]
        self.assertEqual((i['tipo'], i['set'], i['puntos_a'], i['puntos_b']), ('TIEMPO', 1, 12, 9))

    def test_los_goles_no_existen_en_voley(self):
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(self.releer(), 'A', 'GOL')

    def test_los_puntos_son_solo_de_voley(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        fase = FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(futbol, 5), equipo_b=crear_equipo(futbol, 6),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        with self.assertRaisesMessage(ValidationError, 'vóley'):
            gestion.punto_voley(p, 'A', 1)
