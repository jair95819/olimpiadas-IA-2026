"""Verificación y escaneo de alineaciones: validar jugador por jugador y bloquear a los validados."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.utils import timezone

from .. import gestion
from ..alineacion import AlineacionForm
from ..models import Alineacion, Jugador, Partido, VerificacionAlineacion
from .base import convocar, crear_equipo, FutbolBase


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
