"""Operaciones de la Mesa de Control sobre un partido (torneo/gestion.py), la verificación de alineaciones y los
cambios que envían los capitanes."""

from datetime import datetime, timedelta
from datetime import timezone as zona

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from . import detalle as dj
from . import gestion, reloj
from .alineacion import AlineacionForm
from .models import Alineacion, CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido, VerificacionAlineacion
from .tests import crear_equipo


T0 = datetime(2026, 11, 18, 17, 0, tzinfo=zona.utc)  # una hora fija para probar el reloj


def en(minutos, segundos=0):
    return T0 + timedelta(minutes=minutos, seconds=segundos)


def convocar(partido, *jugadores, titular=True):
    for j in jugadores:
        Alineacion.objects.create(partido=partido, jugador=j, titular=titular)


class FutbolBase(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b = crear_equipo(self.futbol, 1), crear_equipo(self.futbol, 2)
        self.a1, self.a2, self.a3 = (Jugador.objects.create(equipo=self.a, nombre=f'A{n}', dorsal=n) for n in (1, 2, 3))
        self.b1, self.b2 = (Jugador.objects.create(equipo=self.b, nombre=f'B{n}', dorsal=n) for n in (1, 2))
        self.p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        convocar(self.p, self.a1, self.a2, self.b1)
        convocar(self.p, self.a3, titular=False)

    def en_vivo(self):
        gestion.iniciar(self.p)
        return Partido.objects.get(pk=self.p.pk)

    def releer(self):
        return Partido.objects.get(pk=self.p.pk)


class EstadoTests(FutbolBase):
    def test_iniciar_solo_un_programado(self):
        gestion.iniciar(self.p)
        self.assertEqual(self.releer().estado, 'en_vivo')
        with self.assertRaises(ValidationError):
            gestion.iniciar(self.releer())

    def test_no_se_anota_nada_sin_iniciar_ni_terminado(self):
        with self.assertRaisesMessage(ValidationError, 'inícialo primero'):
            gestion.agregar_incidencia(self.p, 'A', 'GOL', jugador=self.a1.id, minuto=5)
        p = self.en_vivo()
        gestion.finalizar(p)
        with self.assertRaisesMessage(ValidationError, 'reábrelo'):
            gestion.agregar_incidencia(self.releer(), 'A', 'GOL', minuto=5)

    def test_finalizar_y_reabrir(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'GOL', jugador=self.a1.id, minuto=10)
        gestion.finalizar(self.releer())
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', self.a.id))
        gestion.reabrir(p)
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('en_vivo', None))

    def test_empate_en_grupos_no_pide_ganador(self):
        gestion.finalizar(self.en_vivo())
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', None))

    def test_eliminatoria_empatada_exige_penales(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(), estado='en_vivo')
        with self.assertRaisesMessage(ValidationError, 'penales'):
            gestion.finalizar(p)
        p = Partido.objects.get(pk=p.pk)
        self.assertEqual(p.estado, 'en_vivo')  # no se guardó
        gestion.finalizar(p, desempate='B')
        p = Partido.objects.get(pk=p.pk)
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', self.b.id))

    def test_el_desempate_se_ignora_si_el_resultado_decide(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'GOL', minuto=3)
        gestion.finalizar(self.releer(), desempate='B')
        self.assertEqual(self.releer().ganador_id, self.a.id)

    def test_reabrir_un_walkover_no_se_puede(self):
        p = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'A'},
        )
        with self.assertRaisesMessage(ValidationError, 'walkover'):
            gestion.reabrir(p)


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
        from . import estadisticas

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


class VerificacionTests(FutbolBase):
    def test_verificar_pide_jugadores_convocados(self):
        sin = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        with self.assertRaisesMessage(ValidationError, 'no tiene jugadores convocados'):
            gestion.verificar(sin, self.a)
        gestion.verificar(self.p, self.a, None)
        gestion.verificar(self.p, self.a, None)  # repetir no duplica
        self.assertEqual(VerificacionAlineacion.objects.filter(partido=self.p).count(), 1)

    def test_verificar_un_equipo_que_no_juega(self):
        otro = crear_equipo(self.futbol, 9)
        with self.assertRaises(ValidationError):
            gestion.verificar(self.p, otro)

    def test_una_alineacion_verificada_no_se_puede_cambiar(self):
        gestion.verificar(self.p, self.a, None)
        with self.assertRaisesMessage(ValidationError, 'verificada'):
            Alineacion.objects.create(partido=self.p, jugador=Jugador.objects.create(equipo=self.a, nombre='Nuevo', dorsal=9))
        with self.assertRaisesMessage(ValidationError, 'verificada'):
            Alineacion.objects.get(partido=self.p, jugador=self.a1).save()
        # El otro equipo sigue libre.
        Alineacion.objects.create(partido=self.p, jugador=self.b2)

    def test_el_formulario_bloquea_al_equipo_verificado_y_deja_editar_al_otro(self):
        gestion.verificar(self.p, self.a, None)
        form = AlineacionForm(self.p)
        self.assertTrue(form.fields[f'j{self.a1.id}'].disabled)
        self.assertFalse(form.fields[f'j{self.b2.id}'].disabled)
        datos = {f'a-j{j.id}': '' for j in (self.a1, self.a2, self.a3, self.b1, self.b2)}  # intenta vaciar todo y convocar a B2
        datos[f'a-j{self.b2.id}'] = 'suplente'
        form = AlineacionForm(self.p, datos)
        self.assertTrue(form.guardar())
        self.assertEqual(
            set(self.p.alineacion.values_list('jugador_id', flat=True)),
            {self.a1.id, self.a2.id, self.a3.id, self.b2.id},  # los de A siguen; B1 salió y B2 entró
        )

    def test_quitar_la_verificacion_libera_la_alineacion(self):
        gestion.verificar(self.p, self.a, None)
        gestion.quitar_verificacion(self.p, self.a)
        Alineacion.objects.create(partido=self.p, jugador=Jugador.objects.create(equipo=self.a, nombre='Nuevo', dorsal=9))

    def test_un_jugador_inhabilitado_no_se_convoca_pero_si_ya_estaba_sigue(self):
        nuevo = Jugador.objects.create(equipo=self.a, nombre='Lesionado', dorsal=7, habilitado=False)
        with self.assertRaisesMessage(ValidationError, 'inhabilitado'):
            Alineacion.objects.create(partido=self.p, jugador=nuevo)
        self.assertTrue(AlineacionForm(self.p).fields[f'j{nuevo.id}'].disabled)
        # Quien se lesiona estando convocado sigue en la alineación y se puede editar su rol.
        self.a1.habilitado = False
        self.a1.save()
        form = AlineacionForm(self.p)
        self.assertFalse(form.fields[f'j{self.a1.id}'].disabled)
        Alineacion.objects.get(partido=self.p, jugador=self.a1).save()


class CambiosEnviadosTests(FutbolBase):
    def test_un_cambio_valido(self):
        c = CambioEnviado.objects.create(partido=self.p, equipo=self.a, sale=self.a1, entra=self.a3)
        self.assertEqual(c.estado, 'pendiente')

    def test_un_cambio_invalido(self):
        for datos in (
            {'equipo': self.a, 'sale': self.a1, 'entra': self.a1},  # el mismo
            {'equipo': self.a, 'sale': self.a1, 'entra': self.b1},  # entra uno del rival
            {'equipo': self.b, 'sale': self.a1, 'entra': self.a3},  # no es de ese equipo
        ):
            with self.subTest(datos), self.assertRaises(ValidationError):
                CambioEnviado.objects.create(partido=self.p, **datos)
        sin_alinear = Jugador.objects.create(equipo=self.a, nombre='Fuera', dorsal=8)
        with self.assertRaisesMessage(ValidationError, 'alineación'):
            CambioEnviado.objects.create(partido=self.p, equipo=self.a, sale=self.a1, entra=sin_alinear)

    def test_registrar_lo_pasa_a_incidencia_con_su_minuto(self):
        p = self.en_vivo()
        c = CambioEnviado.objects.create(partido=p, equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.registrar_cambio(c, minuto=25)
        c.refresh_from_db()
        self.assertEqual(c.estado, 'registrado')
        self.assertEqual(
            self.releer().detalle['incidencias'],
            [{'equipo': 'A', 'tipo': 'CAMBIO', 'jugador': self.a1.id, 'entra': self.a3.id, 'minuto': 25}],
        )

    def test_si_no_se_puede_registrar_el_cambio_sigue_pendiente(self):
        p = self.en_vivo()
        c = CambioEnviado.objects.create(partido=p, equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.finalizar(self.releer())  # el partido ya terminó: no se puede registrar
        with self.assertRaises(ValidationError):
            gestion.registrar_cambio(c)
        c.refresh_from_db()
        self.assertEqual(c.estado, 'pendiente')
        self.assertEqual(self.releer().detalle['incidencias'], [])

    def test_descartar_y_no_atender_dos_veces(self):
        c = CambioEnviado.objects.create(partido=self.p, equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.descartar_cambio(c)
        c.refresh_from_db()
        self.assertEqual(c.estado, 'descartado')
        with self.assertRaisesMessage(ValidationError, 'ya se atendió'):
            gestion.descartar_cambio(c)
        with self.assertRaisesMessage(ValidationError, 'ya se atendió'):
            gestion.registrar_cambio(c, minuto=1)

    def test_en_voley_el_cambio_toma_el_set_y_el_marcador(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        a, b = crear_equipo(voley, 5, 'mixto'), crear_equipo(voley, 6, 'mixto')
        j1, j2 = (Jugador.objects.create(equipo=a, nombre=f'V{n}', dorsal=n) for n in (1, 2))
        p = Partido.objects.create(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), estado='en_vivo')
        convocar(p, j1)
        convocar(p, j2, titular=False)  # entra el suplente
        for _ in range(5):
            gestion.punto_voley(Partido.objects.get(pk=p.pk), 'A', 1)
        c = CambioEnviado.objects.create(partido=p, equipo=a, sale=j1, entra=j2)
        gestion.registrar_cambio(c)
        i = Partido.objects.get(pk=p.pk).detalle['incidencias'][0]
        self.assertEqual((i['tipo'], i['set'], i['puntos_a'], i['puntos_b']), ('CAMBIO', 1, 5, 0))


class UsuarioDeLaVerificacion(FutbolBase):
    def test_guarda_quien_verifico(self):
        mesa = get_user_model().objects.create_user('mesa', password='x')
        gestion.verificar(self.p, self.a, mesa)
        self.assertEqual(VerificacionAlineacion.objects.get().verificada_por, mesa)


class EscaneoTests(FutbolBase):
    """La Mesa valida a cada jugador escaneando su DNI o código de estudiante."""

    def setUp(self):
        super().setUp()
        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001', codigo='U0001')
        Jugador.objects.filter(pk=self.a2.pk).update(dni='70000002')
        Jugador.objects.filter(pk=self.a3.pk).update(codigo='U0003')
        Jugador.objects.filter(pk=self.b1.pk).update(dni='70000011')
        Jugador.objects.filter(pk=self.b2.pk).update(dni='70000012')  # del plantel de B, pero no está en la alineación
        self.mesa = get_user_model().objects.create_user('mesa', password='x')

    def validado(self, jugador):
        return Alineacion.objects.get(partido=self.p, jugador=jugador).validado_en is not None

    def test_valida_por_dni(self):
        r = gestion.escanear(self.p, '70000001', self.mesa)
        self.assertEqual((r.jugador, r.equipo, r.ya, r.completo), (self.a1, self.a, False, False))
        a = Alineacion.objects.get(partido=self.p, jugador=self.a1)
        self.assertIsNotNone(a.validado_en)
        self.assertEqual(a.validado_por, self.mesa)

    def test_valida_por_codigo_de_estudiante_sin_importar_mayusculas(self):
        self.assertEqual(gestion.escanear(self.p, 'u0003', self.mesa).jugador, self.a3)

    def test_ignora_espacios_y_el_digito_verificador_del_dni(self):
        self.assertEqual(gestion.escanear(self.p, '  70000002  ', self.mesa).jugador, self.a2)
        Alineacion.objects.filter(jugador=self.a2).update(validado_en=None)
        self.assertEqual(gestion.escanear(self.p, '70000002-5', self.mesa).jugador, self.a2)

    def test_el_codigo_de_estudiante_se_compara_por_sus_numeros(self):
        """«N-» y los dígitos: el prefijo no importa, deben coincidir los números."""
        Jugador.objects.filter(pk=self.a3.pk).update(codigo='N-20231234')
        for leido in ('N-20231234', 'n-20231234', '20231234', ' N-20231234 ', 'N20231234', 'U-20231234'):
            with self.subTest(leido):
                Alineacion.objects.filter(jugador=self.a3).update(validado_en=None)
                self.assertEqual(gestion.escanear(self.p, leido, self.mesa).jugador, self.a3)

    def test_el_codigo_guardado_sin_prefijo_tambien_coincide_con_uno_leido_con_prefijo(self):
        Jugador.objects.filter(pk=self.a3.pk).update(codigo='20231234')
        self.assertEqual(gestion.escanear(self.p, 'N-20231234', self.mesa).jugador, self.a3)

    def test_otros_numeros_no_coinciden(self):
        Jugador.objects.filter(pk=self.a3.pk).update(codigo='N-20231234')
        for leido in ('N-20231235', '2023123', '120231234', 'N-'):
            with self.subTest(leido), self.assertRaises(ValidationError):
                gestion.escanear(self.p, leido, self.mesa)
        self.assertFalse(self.validado(self.a3))

    def test_los_ceros_a_la_izquierda_cuentan(self):
        Jugador.objects.filter(pk=self.a3.pk).update(codigo='N-00123456')
        self.assertEqual(gestion.escanear(self.p, '00123456', self.mesa).jugador, self.a3)
        Alineacion.objects.filter(jugador=self.a3).update(validado_en=None)
        with self.assertRaises(ValidationError):
            gestion.escanear(self.p, '123456', self.mesa)

    def test_el_dni_de_8_digitos_tambien_se_lee_con_un_prefijo(self):
        self.assertEqual(gestion.escanear(self.p, 'N-70000002', self.mesa).jugador, self.a2)

    def test_dos_jugadores_con_los_mismos_numeros_se_rechazan(self):
        Jugador.objects.filter(pk=self.a3.pk).update(codigo='N-20231234')
        Jugador.objects.filter(pk=self.b1.pk).update(codigo='20231234')
        with self.assertRaisesMessage(ValidationError, 'más de un jugador'):
            gestion.escanear(self.p, 'N-20231234', self.mesa)

    def test_leer_dos_veces_no_cambia_nada(self):
        gestion.escanear(self.p, '70000001', self.mesa)
        antes = Alineacion.objects.get(partido=self.p, jugador=self.a1).validado_en
        r = gestion.escanear(self.p, '70000001', self.mesa)
        self.assertTrue(r.ya)
        self.assertEqual(Alineacion.objects.get(partido=self.p, jugador=self.a1).validado_en, antes)

    def test_valida_a_los_dos_equipos_del_partido(self):
        self.assertEqual(gestion.escanear(self.p, '70000011', self.mesa).equipo, self.b)

    def test_un_jugador_del_plantel_que_no_esta_en_la_alineacion_no_ingresa(self):
        with self.assertRaises(ValidationError) as e:
            gestion.escanear(self.p, '70000012', self.mesa)
        mensaje = ' '.join(e.exception.messages)
        self.assertIn('B2', mensaje)
        self.assertIn('no está en la alineación enviada', mensaje)
        self.assertIn('no puede ingresar al encuentro', mensaje)
        self.assertIn('capitán debe ajustar', mensaje)
        self.assertFalse(Alineacion.objects.filter(partido=self.p, jugador=self.b2).exists())

    def test_un_codigo_que_no_es_de_nadie(self):
        with self.assertRaisesMessage(ValidationError, 'no coincide con ningún jugador'):
            gestion.escanear(self.p, '99999999', self.mesa)

    def test_un_jugador_de_otro_equipo_que_no_juega_tampoco(self):
        otro = Jugador.objects.create(equipo=crear_equipo(self.futbol, 9), nombre='Ajeno', dorsal=1, dni='70000099')
        with self.assertRaisesMessage(ValidationError, 'no coincide con ningún jugador'):
            gestion.escanear(self.p, otro.dni, self.mesa)

    def test_un_codigo_vacio(self):
        for texto in ('', '   ', None):
            with self.subTest(texto), self.assertRaisesMessage(ValidationError, 'Escanea o escribe'):
                gestion.escanear(self.p, texto, self.mesa)

    def test_un_codigo_que_coincide_con_dos_jugadores_se_rechaza(self):
        Jugador.objects.filter(pk=self.b1.pk).update(codigo='U0001')  # el mismo código de estudiante que A1
        with self.assertRaisesMessage(ValidationError, 'más de un jugador'):
            gestion.escanear(self.p, 'U0001', self.mesa)
        self.assertFalse(self.validado(self.a1))

    def test_un_inhabilitado_no_ingresa(self):
        Jugador.objects.filter(pk=self.a1.pk).update(habilitado=False)
        with self.assertRaisesMessage(ValidationError, 'inhabilitado'):
            gestion.escanear(self.p, '70000001', self.mesa)
        self.assertFalse(self.validado(self.a1))

    def test_no_se_valida_un_partido_terminado_ni_con_walkover(self):
        terminado = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(), estado='finalizado',
            detalle={'walkover': 'A'},
        )
        convocar(terminado, self.a1)
        with self.assertRaisesMessage(ValidationError, 'ya terminó'):
            gestion.escanear(terminado, '70000001', self.mesa)

    def test_la_alineacion_queda_validada_al_validar_al_ultimo(self):
        self.assertFalse(gestion.escanear(self.p, '70000001', self.mesa).completo)
        self.assertFalse(gestion.escanear(self.p, '70000002', self.mesa).completo)
        self.assertFalse(VerificacionAlineacion.objects.exists())
        ultimo = gestion.escanear(self.p, 'U0003', self.mesa)  # A tiene tres convocados
        self.assertTrue(ultimo.completo)
        v = VerificacionAlineacion.objects.get()
        self.assertEqual((v.equipo, v.verificada_por), (self.a, self.mesa))
        # B sigue pendiente: su alineación es otra
        self.assertFalse(VerificacionAlineacion.objects.filter(equipo=self.b).exists())
        self.assertTrue(gestion.escanear(self.p, '70000011', self.mesa).completo)

    def test_quitar_la_validacion_de_un_jugador_reabre_la_alineacion(self):
        for codigo in ('70000001', '70000002', 'U0003'):
            gestion.escanear(self.p, codigo, self.mesa)
        gestion.quitar_validacion(self.p, self.a2)
        self.assertFalse(self.validado(self.a2))
        self.assertTrue(self.validado(self.a1))  # los demás siguen validados: no hay que escanearlos otra vez
        self.assertFalse(VerificacionAlineacion.objects.exists())
        self.assertTrue(gestion.escanear(self.p, '70000002', self.mesa).completo)

    def test_quitar_la_validacion_de_quien_no_esta_convocado(self):
        with self.assertRaises(ValidationError):
            gestion.quitar_validacion(self.p, self.b2)

    def test_reabrir_la_alineacion_quita_la_validacion_de_todos(self):
        for codigo in ('70000001', '70000002', 'U0003'):
            gestion.escanear(self.p, codigo, self.mesa)
        gestion.quitar_verificacion(self.p, self.a)
        self.assertFalse(any(self.validado(j) for j in (self.a1, self.a2, self.a3)))
        self.assertFalse(VerificacionAlineacion.objects.exists())

    def test_el_atajo_valida_a_todos(self):
        gestion.verificar(self.p, self.a, self.mesa)
        self.assertTrue(all(self.validado(j) for j in (self.a1, self.a2, self.a3)))
        self.assertTrue(VerificacionAlineacion.objects.filter(equipo=self.a).exists())


class ValidadosBloqueadosTests(FutbolBase):
    """Un jugador validado ya no se puede cambiar; los demás sí."""

    def setUp(self):
        super().setUp()
        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001')
        gestion.escanear(self.p, '70000001', None)
        self.a4 = Jugador.objects.create(equipo=self.a, nombre='A4', dorsal=4)

    def datos(self, **roles_):
        d = {f'a-j{j.id}': '' for j in (self.a1, self.a2, self.a3, self.a4, self.b1)}
        d.update({f'a-j{getattr(self, n).id}': rol for n, rol in roles_.items()})
        return d

    def test_el_validado_no_se_puede_quitar_ni_cambiar_de_rol(self):
        form = AlineacionForm(self.p, self.datos(a2='titular'))  # intenta quitar a A1
        self.assertTrue(form.fields[f'j{self.a1.id}'].disabled)
        self.assertTrue(form.guardar())
        a1 = Alineacion.objects.get(partido=self.p, jugador=self.a1)
        self.assertTrue(a1.titular)
        self.assertIsNotNone(a1.validado_en)  # sigue validado
        form = AlineacionForm(self.p, self.datos(a1='suplente', a2='titular'))
        form.guardar()
        self.assertTrue(Alineacion.objects.get(partido=self.p, jugador=self.a1).titular)

    def test_los_no_validados_si_se_reemplazan(self):
        form = AlineacionForm(self.p, self.datos(a4='titular'))  # A2 y A3 salen; entra A4
        self.assertTrue(form.guardar())
        self.assertEqual(
            set(self.p.alineacion.filter(jugador__equipo=self.a).values_list('jugador_id', flat=True)), {self.a1.id, self.a4.id},
        )

    def test_el_nuevo_jugador_hay_que_validarlo(self):
        AlineacionForm(self.p, self.datos(a4='titular')).guardar()
        self.assertIsNone(Alineacion.objects.get(partido=self.p, jugador=self.a4).validado_en)

    def test_avisa_de_los_convocados_sin_dni_ni_codigo(self):
        form = AlineacionForm(self.p, self.datos(a2='titular'))
        form.guardar()
        (aviso,) = form.avisos()
        self.assertIn('A2', aviso)
        self.assertNotIn('A1', aviso)
        self.assertIn('no podrá validarlos', aviso)

    def test_con_un_solo_equipo_no_se_toca_al_rival(self):
        form = AlineacionForm(self.p, self.datos(a2='titular'), equipos=[self.a])  # B1 ya estaba convocado
        self.assertTrue(form.guardar())
        self.assertTrue(Alineacion.objects.filter(partido=self.p, jugador=self.b1).exists())
