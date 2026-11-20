"""Equipos, jugadores y la inhabilitación de un jugador por la Mesa o el árbitro."""

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from ..models import Alineacion, Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, MotivoInhabilitacion, Pais, Partido
from .base import crear_equipo


class EquipoJugadorTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.a = crear_equipo(self.futbol, 1)

    def test_la_abreviatura_del_pais_es_opcional_y_se_guarda_en_mayusculas(self):
        pais = Pais.objects.create(nombre='Chile')
        self.assertEqual(pais.abreviatura, '')  # opcional: a mano
        pais.abreviatura = ' chi '
        pais.save()
        pais.refresh_from_db()
        self.assertEqual(pais.abreviatura, 'CHI')
        self.assertEqual(Pais.objects.create(nombre='Perú', abreviatura='per').abreviatura, 'PER')

    def test_el_admin_deja_llenar_la_abreviatura_desde_la_lista(self):
        from django.contrib import admin

        modelo = admin.site._registry[Pais]
        self.assertIn('abreviatura', modelo.list_display)
        self.assertIn('abreviatura', modelo.list_editable)

    def test_pais_puede_tener_masculino_y_femenino(self):
        Equipo.objects.create(disciplina=self.futbol, genero='femenino', pais=self.a.pais, ciclo=self.a.ciclo)

    def test_un_equipo_por_pais_y_categoria(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Equipo.objects.create(
                disciplina=self.futbol, genero='masculino', pais=self.a.pais,
                ciclo=Ciclo.objects.create(nombre='Otro', numero_orden=9),
            )

    def test_un_equipo_por_ciclo_y_categoria(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Equipo.objects.create(
                disciplina=self.futbol, genero='masculino', ciclo=self.a.ciclo, pais=Pais.objects.create(nombre='Otro'),
            )

    def test_jugador_toma_ciclo_del_equipo(self):
        j = Jugador.objects.create(equipo=self.a, nombre='Uno')
        self.assertEqual(j.ciclo, self.a.ciclo)

    def test_jugador_con_otro_ciclo_rechazado(self):
        otro = Ciclo.objects.create(nombre='Otro', numero_orden=9)
        with self.assertRaises(ValidationError):
            Jugador.objects.create(equipo=self.a, ciclo=otro, nombre='Uno')

    def test_dni_codigo_opcionales_y_vacio_es_null(self):
        j1 = Jugador.objects.create(equipo=self.a, nombre='Uno', dni='', codigo='')
        j2 = Jugador.objects.create(equipo=self.a, nombre='Dos')
        self.assertIsNone(j1.dni)
        self.assertIsNone(j2.codigo)

    def test_dni_ocho_digitos(self):
        j = Jugador(equipo=self.a, ciclo=self.a.ciclo, nombre='Uno', dni='123')
        with self.assertRaises(ValidationError):
            j.full_clean()

    def test_dni_y_codigo_unicos_por_equipo(self):
        Jugador.objects.create(equipo=self.a, nombre='Uno', dni='12345678', codigo='C1')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.create(equipo=self.a, nombre='Dos', dni='12345678')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.create(equipo=self.a, nombre='Tres', codigo='C1')

    def test_dorsal_unico_por_equipo_pero_null_repetible(self):
        Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=10)
        Jugador.objects.create(equipo=self.a, nombre='Sin 1')
        Jugador.objects.create(equipo=self.a, nombre='Sin 2')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.create(equipo=self.a, nombre='Dos', dorsal=10)


class InhabilitacionPorMesaTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.a = crear_equipo(self.futbol, 1)
        self.j = Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=9)

    def test_un_jugador_normal_esta_disponible(self):
        self.assertTrue(self.j.disponible)
        self.assertEqual(self.j.inhabilitacion, '')

    def test_inhabilitar_por_mesa_guarda_motivo_y_momento(self):
        self.j.inhabilitar_por_mesa('roja')
        self.j.refresh_from_db()
        self.assertTrue(self.j.inhabilitado_por_mesa)
        self.assertEqual(self.j.motivo_inhabilitacion, 'roja')
        self.assertIsNotNone(self.j.inhabilitado_desde)
        self.assertFalse(self.j.disponible)
        self.assertEqual(self.j.inhabilitacion, 'Jugador inhabilitado por la Mesa (Tarjeta roja)')

    def test_los_motivos_son_los_conocidos(self):
        self.assertEqual(
            [valor for valor, _ in MotivoInhabilitacion.choices], ['lesion', 'roja', 'expulsion', 'descalificacion'],
        )

    def test_un_motivo_que_no_existe_se_rechaza(self):
        with self.assertRaises(ValidationError):
            self.j.inhabilitar_por_mesa('capricho')
        with self.assertRaises(ValidationError):
            self.j.inhabilitar_por_mesa('')
        self.assertFalse(Jugador.objects.get(pk=self.j.pk).inhabilitado_por_mesa)

    def test_no_se_inhabilita_dos_veces(self):
        self.j.inhabilitar_por_mesa('roja')
        with self.assertRaises(ValidationError):
            self.j.inhabilitar_por_mesa('lesion')
        self.assertEqual(self.j.motivo_inhabilitacion, 'roja')

    def test_retirar_la_deja_como_nueva(self):
        self.j.inhabilitar_por_mesa('roja')
        self.j.retirar_inhabilitacion()
        self.j.refresh_from_db()
        self.assertFalse(self.j.inhabilitado_por_mesa)
        self.assertEqual(self.j.motivo_inhabilitacion, '')
        self.assertIsNone(self.j.inhabilitado_desde)
        self.assertTrue(self.j.disponible)

    def test_no_se_retira_lo_que_no_hay(self):
        with self.assertRaises(ValidationError):
            self.j.retirar_inhabilitacion()

    def test_es_independiente_de_lo_que_marca_el_capitan(self):
        self.j.habilitado = False
        self.j.save()
        self.assertEqual(self.j.inhabilitacion, 'Jugador inhabilitado por su capitán')
        self.j.inhabilitar_por_mesa('lesion')
        self.assertIn('por la Mesa', self.j.inhabilitacion)  # la de la Mesa manda
        self.j.retirar_inhabilitacion()
        self.assertFalse(self.j.disponible)  # el capitán lo sigue teniendo fuera

    def test_la_base_exige_motivo_si_esta_inhabilitado_y_prohibe_motivo_si_no(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.filter(pk=self.j.pk).update(inhabilitado_por_mesa=True)  # sin motivo
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.filter(pk=self.j.pk).update(motivo_inhabilitacion='roja')  # motivo sin inhabilitación

    def test_no_entra_a_una_alineacion_nueva_pero_el_ya_convocado_sigue(self):
        fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        b = crear_equipo(self.futbol, 2)
        partido = Partido.objects.create(fase_grupo=fase, equipo_a=self.a, equipo_b=b, fecha_hora=timezone.now())
        otro = Jugador.objects.create(equipo=self.a, nombre='Dos', dorsal=10)
        Alineacion.objects.create(partido=partido, jugador=otro)  # ya convocado
        self.j.inhabilitar_por_mesa('roja')
        otro.inhabilitar_por_mesa('roja')
        with self.assertRaises(ValidationError) as e:
            Alineacion.objects.create(partido=partido, jugador=self.j)
        self.assertIn('Jugador inhabilitado por la Mesa (Tarjeta roja)', str(e.exception))
        self.assertEqual(partido.alineacion.count(), 1)  # el ya convocado sigue en la lista
