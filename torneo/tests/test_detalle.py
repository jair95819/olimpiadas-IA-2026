"""La forma del JSON de `Partido.detalle` por deporte (`torneo/detalle.py`)."""

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .. import detalle as dj
from .base import FUTBOL, VOLEY, WALKOVER


class DetalleTests(SimpleTestCase):
    def test_ejemplos_de_jair_son_validos(self):
        for tipo, d in (('futbol', FUTBOL), ('voley', VOLEY)):
            dj.validar_detalle(tipo, d)
            dj.validar_detalle(tipo, WALKOVER)

    def test_plantillas_son_validas(self):
        for tipo in dj.PLANTILLAS:
            dj.validar_detalle(tipo, dj.plantilla(tipo))

    def test_rechaza_formas_equivocadas(self):
        malos = [
            ('futbol', {**FUTBOL, 'goles_a': '2'}),
            ('futbol', {**FUTBOL, 'goles_a': True}),
            ('futbol', {**FUTBOL, 'goles_a': -1}),
            ('futbol', {'goles_a': 1, 'goles_b': 0}),  # faltan incidencias
            ('futbol', {**FUTBOL, 'golez_a': 1}),  # clave de más
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'C', 'tipo': 'GOL', 'minuto': 1}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'PATADA', 'minuto': 1}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, 'jugador': 'Carlos Pérez'}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, 'jugador': 0}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, 'jugador': True}]}),
            ('voley', {**VOLEY, 'set_actual': 0}),
            ('voley', {**VOLEY, 'parciales': [VOLEY['parciales'][0]] * 2}),  # set repetido
            ('voley', {**VOLEY, 'sets_a': 3}),  # más sets completos que parciales
            ('voley', {**VOLEY, 'sets_a': 0}),  # faltan dos sets completos
            ('futbol', {'walkover': 'C'}),
            ('futbol', {'walkover': 'B', 'extra': 1}),
            ('futbol', []),
        ]
        for tipo, d in malos:
            with self.subTest(d=d), self.assertRaises(ValidationError):
                dj.validar_detalle(tipo, d)

    def test_lado_ganador(self):
        self.assertEqual(dj.lado_ganador('futbol', FUTBOL), 'A')
        self.assertEqual(dj.lado_ganador('voley', VOLEY), 'A')
        self.assertIsNone(dj.lado_ganador('futbol', {**FUTBOL, 'goles_b': 2}))
        # walkover = lado que gana
        self.assertEqual(dj.lado_ganador('futbol', WALKOVER), 'B')
        self.assertEqual(dj.lado_ganador('futbol', {'walkover': 'A'}), 'A')

    def test_voley_con_set_en_juego(self):
        en_juego = {**VOLEY, 'sets_a': 1, 'sets_b': 1}  # set 3 aún no cuenta
        dj.validar_detalle('voley', en_juego)
        self.assertIsNone(dj.lado_ganador('voley', en_juego))

    def test_incidencia_nombra_al_jugador_por_id(self):
        d = {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'jugador': 7}, {'equipo': 'B', 'tipo': 'ROJA', 'minuto': 9}]}
        dj.validar_detalle('futbol', d)
        self.assertEqual(dj.jugadores_en_incidencias(d), {7})
        self.assertEqual(dj.jugadores_en_incidencias(VOLEY), set())
        self.assertEqual(dj.jugadores_en_incidencias(WALKOVER), set())

    def test_cambio_lleva_al_que_sale_y_al_que_entra(self):
        cambio = {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': 4, 'entra': 9}
        dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [cambio]})
        self.assertEqual(dj.jugadores_en_incidencias({**FUTBOL, 'incidencias': [cambio]}), {4, 9})
        malos = [
            {k: v for k, v in cambio.items() if k != 'entra'},  # falta el que entra
            {k: v for k, v in cambio.items() if k != 'jugador'},  # falta el que sale
            {**cambio, 'entra': 4},  # entra el mismo que sale
            {**cambio, 'tipo': 'GOL'},  # solo un cambio lleva «entra»
        ]
        for incidencia in malos:
            with self.subTest(incidencia=incidencia), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [incidencia]})

    def test_incidencias_de_voley(self):
        cuando = {'set': 2, 'puntos_a': 14, 'puntos_b': 12}
        buenas = [
            {'equipo': 'A', 'tipo': 'ROJA', 'jugador': 3, **cuando},
            {'equipo': 'B', 'tipo': 'EXPULSION', 'jugador': 5, **cuando},
            {'equipo': 'B', 'tipo': 'DESCALIFICACION', **cuando},  # anónima
            {'equipo': 'A', 'tipo': 'CAMBIO', 'jugador': 3, 'entra': 8, **cuando},
            {'equipo': 'B', 'tipo': 'TIEMPO', **cuando},
        ]
        dj.validar_detalle('voley', {**VOLEY, 'incidencias': buenas})
        malas = [
            {'equipo': 'A', 'tipo': 'ROJA', 'minuto': 12},  # el «cuándo» de vóley es set y puntos
            {'equipo': 'A', 'tipo': 'GOL', **cuando},  # no existe en vóley
            {'equipo': 'A', 'tipo': 'AMARILLA', **cuando, 'set': 4},  # es al mejor de 3
            {'equipo': 'A', 'tipo': 'AMARILLA', **cuando, 'puntos_a': -1},
            {'equipo': 'B', 'tipo': 'TIEMPO', 'jugador': 5, **cuando},  # el tiempo es del equipo
            {'equipo': 'A', 'tipo': 'CAMBIO', 'jugador': 3, **cuando},  # falta el que entra
        ]
        for incidencia in malas:
            with self.subTest(incidencia=incidencia), self.assertRaises(ValidationError):
                dj.validar_detalle('voley', {**VOLEY, 'incidencias': [incidencia]})
        with self.assertRaises(ValidationError):  # el fútbol no tiene set
            dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, **cuando}]})

    def test_voley_exige_la_lista_de_incidencias(self):
        with self.assertRaises(ValidationError):
            dj.validar_detalle('voley', {k: v for k, v in VOLEY.items() if k != 'incidencias'})

    def test_asistencia_solo_en_un_gol_con_goleador_distinto(self):
        gol = {'equipo': 'A', 'tipo': 'GOL', 'minuto': 10, 'jugador': 3}
        dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [{**gol, 'asistencia': 8}]})
        malas = [
            {**gol, 'asistencia': 3},  # el goleador no se asiste a sí mismo
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 10, 'asistencia': 8},  # falta el goleador
            {**gol, 'tipo': 'PENAL', 'asistencia': 8},  # solo el gol de jugada
            {'equipo': 'A', 'tipo': 'AMARILLA', 'minuto': 10, 'jugador': 3, 'asistencia': 8},
            {**gol, 'asistencia': '8'},
            {**gol, 'asistencia': 0},
        ]
        for incidencia in malas:
            with self.subTest(incidencia=incidencia), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [incidencia]})

    def test_quienes_asisten_cuentan_como_jugadores_de_la_incidencia(self):
        d = {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'jugador': 7, 'asistencia': 9}]}
        self.assertEqual(dj.jugadores_en_incidencias(d), {7, 9})

    def test_incidencias_nuevas(self):
        d = {**FUTBOL, 'incidencias': [
            {'equipo': 'A', 'tipo': 'AUTOGOL', 'minuto': 3}, {'equipo': 'B', 'tipo': 'PENAL', 'minuto': 7},
        ]}
        dj.validar_detalle('futbol', d)
