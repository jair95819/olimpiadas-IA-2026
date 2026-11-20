"""Anulación de incidencias de fútbol y sus razones (`gestion.anular_incidencia`)."""

from django.core.exceptions import ValidationError

from .. import detalle as dj, gestion
from .base import en, FutbolBase, T0


class AnulacionesTests(FutbolBase):
    """Anular no borra: la incidencia queda marcada y se anota una nueva («Gol anulado»…) con su razón."""

    def anotar(self, tipo='GOL', lado='A', **datos):
        gestion.agregar_incidencia(self.releer(), lado, tipo, **datos)

    def token(self, indice=0):
        return gestion.token_de(self.releer().detalle['incidencias'][indice], indice)

    def test_anular_un_gol_baja_el_marcador_lo_deja_marcado_y_anota_la_anulacion(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar(jugador=self.a1.id, ahora=en(7, 20))
        self.anotar(jugador=self.a2.id, ahora=en(9))
        anulacion = gestion.anular_incidencia(self.releer(), self.token(0), 'FUERA_DE_JUEGO', ahora=en(10, 30))
        d = self.releer().detalle
        self.assertEqual(d['goles_a'], 1)
        self.assertEqual(anulacion, {'equipo': 'A', 'tipo': 'ANULACION', 'anula': 'GOL', 'minuto': 11, 'razon': 'FUERA_DE_JUEGO', 'jugador': self.a1.id})
        self.assertEqual(
            d['incidencias'],
            [
                {'equipo': 'A', 'tipo': 'GOL', 'jugador': self.a1.id, 'minuto': 8, 'anulada': True},
                {'equipo': 'A', 'tipo': 'GOL', 'jugador': self.a2.id, 'minuto': 10},
                anulacion,
            ],
        )

    def test_la_razon_es_opcional(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar(ahora=en(3))
        anulacion = gestion.anular_incidencia(self.releer(), self.token(), ahora=en(4))
        self.assertNotIn('razon', anulacion)
        self.assertNotIn('jugador', anulacion)  # el gol era anónimo

    def test_un_autogol_anulado_baja_al_rival(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar('AUTOGOL', jugador=self.a1.id, ahora=en(2))
        self.assertEqual(self.releer().detalle['goles_b'], 1)
        gestion.anular_incidencia(self.releer(), self.token(), 'VAR', ahora=en(3))
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b']), (0, 0))

    def test_tarjetas_y_penal_no_tocan_el_marcador(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar('AMARILLA', jugador=self.a1.id, ahora=en(2))
        self.anotar('PENAL_SANCIONADO', ahora=en(3))
        gestion.anular_incidencia(self.releer(), self.token(0), 'VAR', ahora=en(4))
        gestion.anular_incidencia(self.releer(), self.token(1), 'VAR', ahora=en(5))
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b']), (0, 0))
        self.assertEqual([i.get('anula') for i in d['incidencias'] if i['tipo'] == 'ANULACION'], ['AMARILLA', 'PENAL_SANCIONADO'])

    def test_el_penal_sancionado_no_suma_pero_el_gol_de_penal_si(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar('PENAL_SANCIONADO', ahora=en(2))
        self.assertEqual(self.releer().detalle['goles_a'], 0)
        self.anotar('PENAL', jugador=self.a1.id, ahora=en(2, 20))
        self.assertEqual(self.releer().detalle['goles_a'], 1)

    def test_el_penal_es_del_equipo_y_no_lleva_jugador(self):
        gestion.iniciar(self.p, ahora=T0)
        with self.assertRaisesMessage(ValidationError, 'no lleva «jugador»'):
            self.anotar('PENAL_SANCIONADO', jugador=self.a1.id, ahora=en(2))
        self.assertEqual(self.releer().detalle['incidencias'], [])
        self.anotar('PENAL_SANCIONADO', lado='B', ahora=en(3))
        self.assertEqual(self.releer().detalle['incidencias'], [{'equipo': 'B', 'tipo': 'PENAL_SANCIONADO', 'minuto': 4}])

    def test_las_razones_dependen_de_lo_que_se_anula(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar('AMARILLA', jugador=self.a1.id, ahora=en(2))
        self.anotar('GOL', ahora=en(3))
        with self.assertRaisesMessage(ValidationError, 'no corresponde'):
            gestion.anular_incidencia(self.releer(), self.token(0), 'FUERA_DE_JUEGO')  # a una tarjeta no se le anula por fuera de juego
        with self.assertRaisesMessage(ValidationError, 'no corresponde'):
            gestion.anular_incidencia(self.releer(), self.token(1), 'INVENTADA')
        for razon in ('FALTA_PREVIA', 'MANO', 'FUERA_DE_JUEGO', 'VAR'):
            self.assertIn(razon, dj.RAZONES_DE['GOL'])
        self.assertEqual(self.releer().detalle['goles_a'], 1)  # nada se guardó

    def test_no_se_anula_dos_veces_ni_una_anulacion(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar(ahora=en(3))
        gestion.anular_incidencia(self.releer(), self.token(0), ahora=en(4))
        with self.assertRaisesMessage(ValidationError, 'ya está anulada'):
            gestion.anular_incidencia(self.releer(), self.token(0))
        with self.assertRaisesMessage(ValidationError, 'ya está anulada'):
            gestion.anular_incidencia(self.releer(), self.token(1))  # la anulación
        self.assertEqual(self.releer().detalle['goles_a'], 0)  # y el marcador no baja de más

    def test_con_la_lista_cambiada_se_rechaza(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar(ahora=en(3))
        with self.assertRaisesMessage(ValidationError, 'cambió'):
            gestion.anular_incidencia(self.releer(), '0:B:GOL:4\'')  # el token no coincide con lo que hay
        with self.assertRaisesMessage(ValidationError, 'cambió'):
            gestion.anular_incidencia(self.releer(), 'basura')
        self.assertEqual(self.releer().detalle['goles_a'], 1)

    def test_en_futbol_no_se_borra_una_incidencia(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar(ahora=en(3))
        with self.assertRaisesMessage(ValidationError, 'se anula'):
            gestion.quitar_incidencia(self.releer(), self.token())

    def test_solo_con_el_partido_en_vivo(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar(ahora=en(3))
        token = self.token()
        gestion.finalizar(self.releer(), ahora=en(5))
        with self.assertRaisesMessage(ValidationError, 'reábrelo'):
            gestion.anular_incidencia(self.releer(), token)

    def test_un_cambio_anulado_no_cambia_quien_esta_en_la_cancha(self):
        gestion.iniciar(self.p, ahora=T0)
        self.anotar('CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(5))
        cancha, banca = gestion.cancha_y_banca(self.releer(), self.a)
        self.assertEqual({j.id for j in cancha}, {self.a2.id, self.a3.id})
        gestion.anular_incidencia(self.releer(), self.token(), ahora=en(6))
        cancha, banca = gestion.cancha_y_banca(self.releer(), self.a)
        self.assertEqual({j.id for j in cancha}, {self.a1.id, self.a2.id})
        self.assertEqual({j.id for j in banca}, {self.a3.id})  # y vuelve a poder entrar

    def test_una_incidencia_anulada_no_cuenta_en_las_estadisticas(self):
        from .. import estadisticas

        gestion.iniciar(self.p, ahora=T0)
        self.anotar(jugador=self.a1.id, asistencia=self.a2.id, ahora=en(3))
        self.anotar('AMARILLA', jugador=self.a2.id, ahora=en(4))
        self.assertEqual([f['total'] for f in estadisticas.estadisticas()['goles']], [1])
        gestion.anular_incidencia(self.releer(), self.token(0), 'VAR', ahora=en(5))
        gestion.anular_incidencia(self.releer(), self.token(1), 'VAR', ahora=en(6))
        e = estadisticas.estadisticas()
        self.assertEqual((e['goles'], e['asistencias'], e['amarillas']), ([], [], []))

    def test_las_anulaciones_se_pueden_corregir_en_la_edicion_completa_sin_perderse(self):
        # la validación de la forma: una anulación dice qué anula y una incidencia anulada es `true`
        base = {'goles_a': 0, 'goles_b': 0}
        dj.validar_detalle('futbol', {**base, 'incidencias': [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'anulada': True},
            {'equipo': 'A', 'tipo': 'ANULACION', 'minuto': 4, 'anula': 'GOL', 'razon': 'MANO'},
        ]})
        for malo in (
            {'equipo': 'A', 'tipo': 'ANULACION', 'minuto': 4},                                    # no dice qué anula
            {'equipo': 'A', 'tipo': 'ANULACION', 'minuto': 4, 'anula': 'GOLAZO'},
            {'equipo': 'A', 'tipo': 'ANULACION', 'minuto': 4, 'anula': 'GOL', 'razon': 'ME_GUSTA'},
            {'equipo': 'A', 'tipo': 'ANULACION', 'minuto': 4, 'anula': 'GOL', 'anulada': True},   # una anulación no se anula
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'anula': 'GOL'},                          # solo una anulación lleva anula
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'razon': 'MANO'},
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'anulada': False},
        ):
            with self.subTest(malo=malo), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', {**base, 'incidencias': [malo]})
