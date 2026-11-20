"""Reloj de un partido de fútbol: dos tiempos de 15 minutos, tiempo adicional y el minuto automático de cada incidencia."""

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from .. import detalle as dj, gestion, reloj
from ..models import Partido
from .base import en, FutbolBase, T0


class HitosDelRelojTests(FutbolBase):
    """Las incidencias llevan el inicio y el fin de cada tiempo (los hitos del reloj)."""

    def test_los_hitos_siguen_las_marcas_del_reloj(self):
        r = reloj.nuevo(T0)
        self.assertEqual([h['clave'] for h in reloj.hitos(r)], ['INICIO_1T'])
        r = reloj.finalizar_primer_tiempo(r, en(15, 40))
        r = reloj.iniciar_segundo_tiempo(r, en(20))
        r = reloj.finalizar(r, en(36))
        hitos = reloj.hitos(r)
        self.assertEqual(
            [(h['etiqueta'], h['texto']) for h in hitos],
            [('Inicio del partido', '00:00'), ('Fin del primer tiempo', '15+00:40'), ('Inicio del segundo tiempo', '15:00'), ('Fin del partido', '30+01:00')],
        )
        self.assertEqual([h['peso'] for h in hitos], [-1, 1, -1, 1])

    def test_sin_reloj_no_hay_hitos(self):
        self.assertEqual(reloj.hitos(None), [])
        self.assertEqual(reloj.hitos({**reloj.nuevo(T0), 'inicio_1t': None}), [])

    def test_si_termino_en_el_primer_tiempo_el_fin_marca_donde_se_detuvo(self):
        self.assertEqual(reloj.hitos(reloj.finalizar(reloj.nuevo(T0), en(9, 30)))[-1]['texto'], '09:30')


class MinutoTests(SimpleTestCase):
    """La regla pura: el minuto que está en juego, y el tiempo adicional pasado el 15 y el 30."""

    def test_sin_iniciar(self):
        self.assertEqual(reloj.periodo(None), 'sin_iniciar')
        self.assertEqual(reloj.minuto(None, en(5)), (0, 0))
        self.assertEqual(reloj.estado(None, en(5))['texto'], '')

    def test_el_primer_tiempo_cuenta_el_minuto_en_juego(self):
        r = reloj.nuevo(T0)
        self.assertEqual(reloj.minuto(r, en(0)), (1, 0))
        self.assertEqual(reloj.minuto(r, en(0, 59)), (1, 0))
        self.assertEqual(reloj.minuto(r, en(7, 30)), (8, 0))
        self.assertEqual(reloj.minuto(r, en(14, 59)), (15, 0))

    def test_pasados_los_15_sin_finalizar_es_tiempo_adicional(self):
        r = reloj.nuevo(T0)
        self.assertEqual(reloj.minuto(r, en(15)), (15, 1))
        self.assertEqual(reloj.minuto(r, en(16, 30)), (15, 2))
        self.assertEqual(reloj.estado(r, en(16, 30))['texto'], '15+01:30')
        self.assertEqual(reloj.estado(r, en(3))['texto'], '03:00')

    def test_el_reloj_muestra_los_segundos(self):
        r = reloj.nuevo(T0)
        for cuando, texto in [
            (en(0), '00:00'), (en(0, 59), '00:59'), (en(7, 32), '07:32'), (en(14, 59), '14:59'),
            (en(15), '15+00:00'), (en(15, 5), '15+00:05'), (en(16, 30), '15+01:30'), (en(17, 59), '15+02:59'),
        ]:
            with self.subTest(texto=texto):
                self.assertEqual(reloj.estado(r, cuando)['texto'], texto)

    def test_el_segundo_tiempo_arranca_en_el_15_00_aunque_el_primero_se_haya_alargado(self):
        r = reloj.iniciar_segundo_tiempo(reloj.finalizar_primer_tiempo(reloj.nuevo(T0), en(16, 40)), en(30))
        for cuando, texto in [(en(30), '15:00'), (en(30, 1), '15:01'), (en(40, 15), '25:15'), (en(44, 59), '29:59'), (en(45), '30+00:00'), (en(46, 20), '30+01:20')]:
            with self.subTest(texto=texto):
                self.assertEqual(reloj.estado(r, cuando)['texto'], texto)

    def test_el_minuto_de_las_incidencias_sigue_siendo_el_que_esta_en_juego(self):
        # a los 07:32 el reloj dice 07:32 y la incidencia es del 8'
        self.assertEqual((reloj.estado(reloj.nuevo(T0), en(7, 32))['texto'], reloj.minuto(reloj.nuevo(T0), en(7, 32))), ('07:32', (8, 0)))

    def test_el_entretiempo_detiene_el_reloj(self):
        r = reloj.finalizar_primer_tiempo(reloj.nuevo(T0), en(15, 30))
        self.assertEqual(reloj.periodo(r), 'entretiempo')
        e = reloj.estado(r, en(40))  # por mucho que pase el tiempo
        self.assertEqual((e['texto'], e['minuto'], e['adicional']), ('Entretiempo', 15, 1))

    def test_el_segundo_tiempo_sigue_en_el_16_y_tiene_su_tiempo_adicional(self):
        r = reloj.iniciar_segundo_tiempo(reloj.finalizar_primer_tiempo(reloj.nuevo(T0), en(15)), en(20))
        self.assertEqual(reloj.periodo(r), 'segundo_tiempo')
        self.assertEqual(reloj.minuto(r, en(20)), (16, 0))
        self.assertEqual(reloj.minuto(r, en(34, 59)), (30, 0))
        self.assertEqual(reloj.minuto(r, en(35)), (30, 1))
        self.assertEqual(reloj.minuto(r, en(38)), (30, 4))

    def test_finalizar_detiene_el_reloj_donde_estaba(self):
        r = reloj.finalizar(reloj.nuevo(T0), en(9))  # el partido se acabó en el primer tiempo
        self.assertEqual((reloj.periodo(r), reloj.minuto(r, en(500))), ('terminado', (10, 0)))
        completo = reloj.finalizar(reloj.iniciar_segundo_tiempo(reloj.finalizar_primer_tiempo(reloj.nuevo(T0), en(15)), en(18)), en(33))
        self.assertEqual(reloj.minuto(completo, en(500)), (30, 1))

    def test_reabrir_retoma_el_reloj_sin_contar_lo_que_estuvo_cerrado(self):
        r = reloj.iniciar_segundo_tiempo(reloj.finalizar_primer_tiempo(reloj.nuevo(T0), en(15)), en(16))
        cerrado = reloj.finalizar(r, en(21))  # 5 minutos de 2T: va por el 21'
        self.assertEqual(reloj.minuto(cerrado, en(21)), (21, 0))
        abierto = reloj.reanudar(cerrado, en(60))  # se reabre una hora después
        self.assertEqual(reloj.periodo(abierto), 'segundo_tiempo')
        self.assertEqual(reloj.minuto(abierto, en(60)), (21, 0))
        self.assertEqual(reloj.minuto(abierto, en(63)), (24, 0))
        # Si terminó en el primer tiempo o en el entretiempo, también sigue ahí
        self.assertEqual(reloj.minuto(reloj.reanudar(reloj.finalizar(reloj.nuevo(T0), en(9)), en(100)), en(100)), (10, 0))
        descanso = reloj.finalizar(reloj.finalizar_primer_tiempo(reloj.nuevo(T0), en(15)), en(16))
        self.assertEqual(reloj.periodo(reloj.reanudar(descanso, en(30))), 'entretiempo')

    def test_las_transiciones_fuera_de_orden_se_rechazan(self):
        r = reloj.nuevo(T0)
        with self.assertRaises(ValidationError):
            reloj.iniciar_segundo_tiempo(r, en(15))  # falta finalizar el primero
        descanso = reloj.finalizar_primer_tiempo(r, en(15))
        with self.assertRaises(ValidationError):
            reloj.finalizar_primer_tiempo(descanso, en(16))

    def test_adicional_anunciado(self):
        r = reloj.con_adicional(reloj.nuevo(T0), 1, 3)
        self.assertEqual(reloj.estado(r, en(16))['anunciado'], 3)
        self.assertEqual(reloj.estado(r, en(16))['texto'], '15+01:00')  # lo anunciado no detiene el reloj: lo detiene la Mesa
        with self.assertRaises(ValidationError):
            reloj.con_adicional(r, 3, 1)
        with self.assertRaises(ValidationError):
            reloj.con_adicional(r, 1, -1)
        with self.assertRaises(ValidationError):
            reloj.con_adicional(r, 1, reloj.MAX_ADICIONAL + 1)

    def test_alinear_con_el_estado_elegido_a_mano(self):
        self.assertIsNone(reloj.alinear(reloj.nuevo(T0), 'programado', en(1)))
        self.assertEqual(reloj.periodo(reloj.alinear(None, 'en_vivo', en(1))), 'primer_tiempo')
        self.assertIsNone(reloj.alinear(None, 'finalizado', en(1)))  # un partido viejo, sin reloj, se queda sin reloj
        self.assertEqual(reloj.periodo(reloj.alinear(reloj.nuevo(T0), 'finalizado', en(5))), 'terminado')
        terminado = reloj.finalizar(reloj.nuevo(T0), en(5))
        self.assertEqual(reloj.periodo(reloj.alinear(terminado, 'en_vivo', en(9))), 'primer_tiempo')


class FormaTests(SimpleTestCase):
    FUTBOL = {'goles_a': 0, 'goles_b': 0, 'incidencias': []}

    def test_un_reloj_valido_y_el_detalle_sin_reloj(self):
        dj.validar_detalle('futbol', self.FUTBOL)
        dj.validar_detalle('futbol', {**self.FUTBOL, 'reloj': reloj.nuevo(T0)})

    def test_reloj_mal_formado(self):
        malos = [
            {**reloj.nuevo(T0), 'sobra': 1},
            {**reloj.nuevo(T0), 'inicio_1t': 'ayer'},
            {**reloj.nuevo(T0), 'inicio_1t': '2026-11-18T17:00:00'},  # sin zona
            {**reloj.nuevo(T0), 'adicional_1t': -1},
            {**reloj.nuevo(T0), 'adicional_2t': True},
            {**reloj.nuevo(T0), 'inicio_1t': None, 'fin': en(5).isoformat()},  # terminó sin empezar
            {**reloj.nuevo(T0), 'inicio_2t': en(16).isoformat()},  # segundo tiempo sin terminar el primero
            {**reloj.nuevo(T0), 'fin_1t': en(-5).isoformat()},  # fuera de orden
            'reloj',
        ]
        for r in malos:
            with self.subTest(r=r), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', {**self.FUTBOL, 'reloj': r})

    def incidencia(self, **extra):
        return {**self.FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', **extra}]}

    def test_minuto_de_0_a_30_y_adicional_solo_pasado_el_15_o_el_30(self):
        dj.validar_detalle('futbol', self.incidencia(minuto=30))
        dj.validar_detalle('futbol', self.incidencia(minuto=15, adicional=2))
        dj.validar_detalle('futbol', self.incidencia(minuto=30, adicional=1))
        for malo in ({'minuto': 31}, {'minuto': 10, 'adicional': 1}, {'minuto': 15, 'adicional': 0}, {'minuto': 15, 'adicional': 99}):
            with self.subTest(malo=malo), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', self.incidencia(**malo))

    def test_el_voley_no_lleva_adicional(self):
        voley = {
            'set_actual': 1, 'sets_a': 0, 'sets_b': 0, 'parciales': [{'set': 1, 'puntos_a': 1, 'puntos_b': 0}],
            'incidencias': [{'equipo': 'A', 'tipo': 'AMARILLA', 'set': 1, 'puntos_a': 1, 'puntos_b': 0, 'adicional': 1}],
        }
        with self.assertRaises(ValidationError):
            dj.validar_detalle('voley', voley)


class ReloGestionTests(FutbolBase):
    def test_iniciar_pone_a_correr_el_primer_tiempo(self):
        gestion.iniciar(self.p, ahora=T0)
        p = self.releer()
        self.assertEqual(p.estado, 'en_vivo')
        self.assertEqual(p.detalle['reloj'], reloj.nuevo(T0))
        self.assertEqual((p.detalle['goles_a'], p.detalle['incidencias']), (0, []))

    def test_el_minuto_de_la_incidencia_sale_del_reloj(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a1.id, ahora=en(7, 20))
        gestion.agregar_incidencia(self.releer(), 'B', 'AMARILLA', jugador=self.b1.id, ahora=en(15, 40))  # tiempo adicional
        incidencias = self.releer().detalle['incidencias']
        self.assertEqual(incidencias[0], {'equipo': 'A', 'tipo': 'GOL', 'jugador': self.a1.id, 'minuto': 8})
        self.assertEqual(incidencias[1], {'equipo': 'B', 'tipo': 'AMARILLA', 'jugador': self.b1.id, 'minuto': 15, 'adicional': 1})

    def test_partido_completo_con_dos_tiempos(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.finalizar_primer_tiempo(self.releer(), ahora=en(15, 20))
        self.assertEqual(self.releer().detalle['reloj']['fin_1t'], en(15, 20).isoformat())
        gestion.iniciar_segundo_tiempo(self.releer(), ahora=en(25))
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a2.id, ahora=en(30))  # 5 min de 2T → 21'
        gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(40, 30))  # 30+1'
        gestion.finalizar(self.releer(), ahora=en(41))
        p = self.releer()
        self.assertEqual(p.estado, 'finalizado')
        self.assertEqual([(i['minuto'], i.get('adicional', 0)) for i in p.detalle['incidencias']], [(21, 0), (30, 1)])
        self.assertEqual(reloj.periodo(p.detalle['reloj']), 'terminado')

    def test_las_incidencias_del_tiempo_adicional_van_despues_de_las_del_minuto_15(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', ahora=en(16, 10))  # 15+2'
        gestion.agregar_incidencia(self.releer(), 'B', 'GOL', ahora=en(14, 50))  # 15'
        self.assertEqual([(i['minuto'], i.get('adicional', 0)) for i in self.releer().detalle['incidencias']], [(15, 0), (15, 2)])

    def test_el_orden_de_los_botones_de_tiempo(self):
        gestion.iniciar(self.p, ahora=T0)
        with self.assertRaisesMessage(ValidationError, 'después de finalizar el primero'):
            gestion.iniciar_segundo_tiempo(self.releer())
        gestion.finalizar_primer_tiempo(self.releer(), ahora=en(15))
        with self.assertRaisesMessage(ValidationError, 'no está en juego'):
            gestion.finalizar_primer_tiempo(self.releer())

    def test_los_botones_de_tiempo_piden_el_partido_en_vivo(self):
        with self.assertRaisesMessage(ValidationError, 'inícialo primero'):
            gestion.finalizar_primer_tiempo(self.p)
        with self.assertRaisesMessage(ValidationError, 'inícialo primero'):
            gestion.tiempo_adicional(self.p, 1, 1)

    def test_tiempo_adicional_sube_y_baja_con_limites(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.tiempo_adicional(self.releer(), 1, 1)
        gestion.tiempo_adicional(self.releer(), 1, 1)
        gestion.tiempo_adicional(self.releer(), 2, 1)
        self.assertEqual((self.releer().detalle['reloj']['adicional_1t'], self.releer().detalle['reloj']['adicional_2t']), (2, 1))
        gestion.tiempo_adicional(self.releer(), 1, -1)
        self.assertEqual(self.releer().detalle['reloj']['adicional_1t'], 1)
        with self.assertRaises(ValidationError):
            gestion.tiempo_adicional(self.releer(), 2, -2)
        with self.assertRaises(ValidationError):
            gestion.tiempo_adicional(self.releer(), 3, 1)

    def test_reabrir_retoma_el_reloj(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.finalizar(self.releer(), ahora=en(5))
        gestion.reabrir(self.releer(), ahora=en(65))
        r = self.releer().detalle['reloj']
        self.assertEqual(reloj.minuto(r, en(65)), (6, 0))  # la hora cerrada no cuenta
        self.assertEqual(reloj.minuto(r, en(68)), (9, 0))

    def test_un_partido_en_vivo_sin_reloj_no_inventa_el_minuto(self):
        p = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=self.p.fecha_hora, estado='en_vivo',
            detalle={'goles_a': 0, 'goles_b': 0, 'incidencias': []},
        )
        with self.assertRaisesMessage(ValidationError, 'no tiene reloj'):
            gestion.agregar_incidencia(p, 'A', 'GOL')
        with self.assertRaisesMessage(ValidationError, 'no tiene reloj'):
            gestion.finalizar_primer_tiempo(p)
        gestion.agregar_incidencia(p, 'A', 'GOL', minuto=7)  # a mano sí
        self.assertEqual(Partido.objects.get(pk=p.pk).detalle['incidencias'][0]['minuto'], 7)
