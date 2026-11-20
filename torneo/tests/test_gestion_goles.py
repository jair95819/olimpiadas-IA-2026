"""Goles, penales, autogoles, tarjetas y quién puede hacer qué en la cancha (`torneo/gestion/incidencias.py`)."""

from django.core.exceptions import ValidationError
from django.utils import timezone

from .. import gestion
from ..models import Partido
from .base import en, FutbolBase, T0


class GolesTests(FutbolBase):
    def test_gol_con_goleador_y_asistencia_sube_el_marcador(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'GOL', jugador=self.a1.id, asistencia=self.a2.id, minuto=14)
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b']), (1, 0))
        self.assertEqual(d['incidencias'], [{'equipo': 'A', 'tipo': 'GOL', 'jugador': self.a1.id, 'asistencia': self.a2.id, 'minuto': 14}])

    def test_gol_anonimo_cuenta(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'B', 'GOL', minuto=20)
        self.assertEqual(self.releer().detalle['goles_b'], 1)

    def test_penal_suma_y_el_autogol_suma_al_rival(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'PENAL', jugador=self.a1.id, minuto=15)
        gestion.agregar_incidencia(self.releer(), 'A', 'AUTOGOL', jugador=self.a2.id, minuto=25)
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b']), (1, 1))  # el autogol de A lo suma B

    def test_tarjetas_y_cambios_no_tocan_el_marcador(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'AMARILLA', jugador=self.a1.id, minuto=10)
        gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, minuto=20)
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b'], len(d['incidencias'])), (0, 0, 2))

    def test_las_incidencias_quedan_en_orden_de_minuto(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'GOL', minuto=28)
        gestion.agregar_incidencia(self.releer(), 'B', 'AMARILLA', minuto=10)
        gestion.agregar_incidencia(self.releer(), 'A', 'ROJA', minuto=15)
        self.assertEqual([i['minuto'] for i in self.releer().detalle['incidencias']], [10, 15, 28])

    def test_un_jugador_que_no_esta_convocado_se_rechaza_y_no_se_guarda_nada(self):
        p = self.en_vivo()
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(p, 'B', 'GOL', jugador=self.b2.id, minuto=5)  # B2 no está en la alineación
        d = self.releer().detalle
        self.assertEqual((d['goles_b'], d['incidencias']), (0, []))

    def test_jugador_del_otro_equipo_se_rechaza(self):
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(self.en_vivo(), 'A', 'GOL', jugador=self.b1.id, minuto=5)

    def test_un_minuto_fijado_a_mano_fuera_de_los_30_se_rechaza(self):
        p = self.en_vivo()
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(p, 'A', 'GOL', minuto=31)
        self.assertEqual(self.releer().detalle['incidencias'], [])

    def test_un_cambio_pide_los_dos_jugadores(self):
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(self.en_vivo(), 'A', 'CAMBIO', jugador=self.a1.id, minuto=20)

    def test_tipo_que_no_existe(self):
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(self.en_vivo(), 'A', 'PATADA', minuto=5)

    def test_con_walkover_no_se_anota(self):
        p = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'A'},
        )
        with self.assertRaises(ValidationError):
            gestion.agregar_incidencia(p, 'A', 'GOL', minuto=1)


class QuienPuedeHacerQueTests(FutbolBase):
    """Solo juegan (anotan, asisten, hacen un cambio) los que están en la cancha; un suplente solo puede ser amonestado."""

    def test_un_suplente_no_anota_ni_da_asistencias(self):
        gestion.iniciar(self.p, ahora=T0)
        for tipo in ('GOL', 'PENAL', 'AUTOGOL'):
            with self.subTest(tipo=tipo), self.assertRaisesMessage(ValidationError, 'solo puede ser amonestado'):
                gestion.agregar_incidencia(self.releer(), 'A', tipo, jugador=self.a3.id, ahora=en(2))  # A3 es suplente
        with self.assertRaisesMessage(ValidationError, 'solo puede ser amonestado'):
            gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a1.id, asistencia=self.a3.id, ahora=en(2))
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b'], d['incidencias']), (0, 0, []))  # nada se guardó

    def test_un_suplente_si_puede_ser_amonestado_o_expulsado(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'AMARILLA', jugador=self.a3.id, ahora=en(2))
        gestion.agregar_incidencia(self.releer(), 'A', 'ROJA', jugador=self.a3.id, ahora=en(3))
        self.assertEqual([i['tipo'] for i in self.releer().detalle['incidencias']], ['AMARILLA', 'ROJA'])

    def test_un_titular_si_anota_y_asiste(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a1.id, asistencia=self.a2.id, ahora=en(2))
        gestion.agregar_incidencia(self.releer(), 'A', 'PENAL', jugador=self.a2.id, ahora=en(3))
        gestion.agregar_incidencia(self.releer(), 'A', 'AUTOGOL', jugador=self.a1.id, ahora=en(4))
        self.assertEqual(self.releer().detalle['goles_a'], 2)
        self.assertEqual(self.releer().detalle['goles_b'], 1)

    def test_el_suplente_que_entra_por_un_cambio_ya_puede_anotar_y_el_que_salio_ya_no(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(5))
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a3.id, ahora=en(6))  # entró: ya está en la cancha
        with self.assertRaisesMessage(ValidationError, 'solo puede ser amonestado'):
            gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a1.id, ahora=en(7))  # salió
        self.assertEqual(self.releer().detalle['goles_a'], 1)

    def test_un_cambio_anulado_devuelve_al_titular_a_la_cancha(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(5))
        token = gestion.token_de(self.releer().detalle['incidencias'][0], 0)
        gestion.anular_incidencia(self.releer(), token, ahora=en(6))
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a1.id, ahora=en(7))  # volvió a estar en la cancha
        self.assertEqual(self.releer().detalle['goles_a'], 1)

    def test_un_gol_anonimo_sigue_valiendo(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', ahora=en(2))
        self.assertEqual(self.releer().detalle['goles_a'], 1)

    def test_en_un_cambio_sale_un_titular_y_entra_un_suplente(self):
        gestion.iniciar(self.p, ahora=T0)
        with self.assertRaisesMessage(ValidationError, 'está en la cancha'):
            gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a3.id, entra=self.a1.id, ahora=en(2))  # al revés
        with self.assertRaisesMessage(ValidationError, 'suplente disponible'):
            gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a2.id, ahora=en(2))  # entra otro titular
        gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(3))
        with self.assertRaisesMessage(ValidationError, 'está en la cancha'):
            gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(4))  # A1 ya salió
        self.assertEqual(len(self.releer().detalle['incidencias']), 1)

    def test_en_futbol_quien_salio_no_vuelve_a_entrar(self):
        gestion.iniciar(self.p, ahora=T0)
        gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a1.id, entra=self.a3.id, ahora=en(3))
        with self.assertRaisesMessage(ValidationError, 'suplente disponible'):
            gestion.agregar_incidencia(self.releer(), 'A', 'CAMBIO', jugador=self.a3.id, entra=self.a1.id, ahora=en(4))
