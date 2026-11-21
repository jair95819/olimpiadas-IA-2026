"""Roles, entrada al panel y separación de lo que ve cada rol."""

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from torneo.models import FaseGrupo, Partido

from .. import roles
from ..models import Capitan
from .base import Datos, Usuario


class RolesTests(Datos):
    def test_cada_usuario_tiene_su_rol(self):
        self.assertEqual(roles.rol_de(self.admin), roles.ADMINISTRADOR)
        self.assertEqual(roles.rol_de(self.mesa), roles.MESA)
        self.assertEqual(roles.rol_de(self.capi), roles.CAPITAN)
        self.assertIsNone(roles.rol_de(self.sin_rol))

    def test_un_usuario_inactivo_no_tiene_rol(self):
        self.mesa.is_active = False
        self.assertIsNone(roles.rol_de(self.mesa))

    def test_los_grupos_existen_por_migracion(self):
        self.assertEqual(
            set(Group.objects.values_list('name', flat=True)), {roles.GRUPO_MESA, roles.GRUPO_CAPITANES},
        )

    def test_ser_capitan_mete_al_grupo_y_dejar_de_serlo_lo_saca(self):
        nuevo = Usuario.objects.create_user('nuevo', password='x')
        self.assertIsNone(roles.rol_de(nuevo))
        c1 = Capitan.objects.create(usuario=nuevo, equipo=self.a)
        c2 = Capitan.objects.create(usuario=nuevo, equipo=self.b)
        self.assertEqual(roles.rol_de(nuevo), roles.CAPITAN)
        c1.delete()
        self.assertEqual(roles.rol_de(nuevo), roles.CAPITAN)  # aún capitanea otro equipo
        c2.delete()
        self.assertIsNone(roles.rol_de(nuevo))

    def test_borrar_al_usuario_no_rompe_la_senal(self):
        nuevo = Usuario.objects.create_user('temporal', password='x')
        Capitan.objects.create(usuario=nuevo, equipo=self.b)
        nuevo.delete()  # borra en cascada su capitanía
        self.assertFalse(Capitan.objects.filter(equipo=self.b).exists())

    def test_un_equipo_no_repite_capitan(self):
        from django.db import IntegrityError, transaction

        with self.assertRaises(IntegrityError), transaction.atomic():
            Capitan.objects.create(usuario=self.capi, equipo=self.a)


class AccesoTests(Datos):
    def entrar(self, usuario, **extra):
        return self.client.post(reverse('panel:entrar'), {'username': usuario, 'password': 'x', **extra})

    def test_cada_rol_cae_en_su_pantalla(self):
        for usuario, destino in (
            ('admin', reverse('admin:index')),
            ('mesa', reverse('panel:mesa')),
            ('capi', reverse('panel:capitan')),
        ):
            with self.subTest(usuario):
                self.client.logout()
                self.assertRedirects(self.entrar(usuario), reverse('panel:inicio'), fetch_redirect_response=False)
                self.assertRedirects(self.client.get(reverse('panel:inicio')), destino)

    def test_sin_rol_ve_el_aviso_y_no_pasa(self):
        self.client.force_login(self.sin_rol)
        r = self.client.get(reverse('panel:inicio'))
        self.assertContains(r, 'todavía no tiene un rol', status_code=403)
        for nombre in ('panel:mesa', 'panel:capitan'):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 403)

    def test_clave_incorrecta_avisa(self):
        r = self.client.post(reverse('panel:entrar'), {'username': 'mesa', 'password': 'mala'})
        self.assertContains(r, 'Usuario, correo o contraseña incorrectos')

    def test_entra_con_el_correo_sin_importar_mayusculas(self):
        Usuario.objects.filter(pk=self.mesa.pk).update(email='Mesa@Olimpiadas.pe')
        for escrito in ('mesa@olimpiadas.pe', ' MESA@OLIMPIADAS.PE '):
            with self.subTest(escrito):
                self.client.logout()
                self.assertRedirects(self.entrar(escrito), reverse('panel:inicio'), fetch_redirect_response=False)
                self.assertRedirects(self.client.get(reverse('panel:inicio')), reverse('panel:mesa'))

    def test_el_correo_con_clave_mala_o_desconocido_no_entra(self):
        Usuario.objects.filter(pk=self.mesa.pk).update(email='mesa@olimpiadas.pe')
        r = self.client.post(reverse('panel:entrar'), {'username': 'mesa@olimpiadas.pe', 'password': 'mala'})
        self.assertContains(r, 'Usuario, correo o contraseña incorrectos')
        self.assertContains(self.entrar('otro@olimpiadas.pe'), 'Usuario, correo o contraseña incorrectos')

    def test_un_correo_compartido_no_entra_pero_el_usuario_si(self):
        Usuario.objects.filter(pk__in=(self.mesa.pk, self.capi.pk)).update(email='comun@olimpiadas.pe')
        self.assertContains(self.entrar('comun@olimpiadas.pe'), 'Usuario, correo o contraseña incorrectos')
        self.assertRedirects(self.entrar('mesa'), reverse('panel:inicio'), fetch_redirect_response=False)

    def test_un_usuario_inactivo_no_entra_con_su_correo(self):
        Usuario.objects.filter(pk=self.mesa.pk).update(email='mesa@olimpiadas.pe', is_active=False)
        self.assertContains(self.entrar('mesa@olimpiadas.pe'), 'Usuario, correo o contraseña incorrectos')

    def test_un_usuario_con_arroba_sigue_entrando_por_su_usuario(self):
        Usuario.objects.create_user('ana@ciclo', password='x')
        self.assertRedirects(self.entrar('ana@ciclo'), reverse('panel:inicio'), fetch_redirect_response=False)

    def test_respeta_next(self):
        url = reverse('panel:marcador', args=[self.propio.pk])
        r = self.entrar('mesa', next=url)
        self.assertRedirects(r, url, fetch_redirect_response=False)

    def test_sin_sesion_todo_pide_entrar(self):
        for url in (
            reverse('panel:mesa'), reverse('panel:capitan'),
            reverse('panel:marcador', args=[self.propio.pk]), reverse('panel:alineacion', args=[self.propio.pk]),
        ):
            with self.subTest(url):
                r = self.client.get(url)
                self.assertRedirects(r, f'{reverse("panel:entrar")}?next={url}', fetch_redirect_response=False)

    def test_salir_solo_por_post(self):
        self.client.force_login(self.mesa)
        self.assertEqual(self.client.get(reverse('panel:salir')).status_code, 405)
        self.assertRedirects(self.client.post(reverse('panel:salir')), reverse('panel:entrar'))
        self.assertEqual(self.client.get(reverse('panel:mesa')).status_code, 302)

    def test_el_login_ya_dentro_lleva_al_inicio(self):
        self.client.force_login(self.mesa)
        self.assertRedirects(self.client.get(reverse('panel:entrar')), reverse('panel:inicio'), fetch_redirect_response=False)


class SeparacionDeRolesTests(Datos):
    """Qué puede ver cada rol: la Mesa no es Capitán, el Capitán no toca marcadores y ninguno entra al admin."""

    def ir(self, usuario, nombre, *args, metodo='get'):
        self.client.force_login(usuario)
        return getattr(self.client, metodo)(reverse(nombre, args=args))

    def test_mesa_abre_sus_pantallas_y_no_la_del_capitan(self):
        pk = self.propio.pk
        for nombre, args in (
            ('panel:mesa', ()), ('panel:partido', (pk,)), ('panel:marcador', (pk,)), ('panel:alineacion', (pk,)),
            ('panel:cambios', ()), ('panel:inhabilitados', ()),
        ):
            with self.subTest(nombre):
                self.assertEqual(self.ir(self.mesa, nombre, *args).status_code, 200)
        self.assertEqual(self.ir(self.mesa, 'panel:capitan').status_code, 403)

    def test_capitan_no_abre_la_mesa_ni_guarda_marcadores(self):
        pk = self.propio.pk
        for nombre, args in (
            ('panel:mesa', ()), ('panel:partido', (pk,)), ('panel:accion', (pk,)), ('panel:marcador', (pk,)),
            ('panel:alineacion', (pk,)), ('panel:cambios', ()), ('panel:inhabilitados', ()),
        ):
            with self.subTest(nombre):
                self.assertEqual(self.ir(self.capi, nombre, *args).status_code, 403)
                self.assertEqual(self.ir(self.capi, nombre, *args, metodo='post').status_code, 403)
        self.assertEqual(self.ir(self.capi, 'panel:capitan').status_code, 200)

    def test_el_administrador_abre_todo(self):
        pk = self.propio.pk
        for nombre, args in (
            ('panel:mesa', ()), ('panel:capitan', ()), ('panel:marcador', (pk,)), ('panel:alineacion', (pk,)),
        ):
            with self.subTest(nombre):
                self.assertEqual(self.ir(self.admin, nombre, *args).status_code, 200)

    def test_mesa_y_capitan_no_entran_al_admin_de_django(self):
        for usuario in (self.mesa, self.capi):
            with self.subTest(usuario.username):
                self.client.force_login(usuario)
                r = self.client.get(reverse('admin:index'))
                self.assertEqual(r.status_code, 302)
                self.assertIn('/admin/login/', r['Location'])

    def test_mesa_y_capitan_no_entran_a_la_api_cerrada(self):
        # DRF queda cerrado por defecto (IsAdminUser): un usuario de panel no es staff.
        from rest_framework.permissions import IsAdminUser
        from rest_framework.test import APIRequestFactory

        peticion = APIRequestFactory().get('/')
        for usuario in (self.mesa, self.capi):
            peticion.user = usuario
            self.assertFalse(IsAdminUser().has_permission(peticion, None))

    def test_capitan_ve_solo_los_partidos_de_sus_equipos(self):
        r = self.ir(self.capi, 'panel:capitan')
        self.assertEqual(r.context['proximo'].pk, self.propio.pk)
        self.assertEqual(r.context['por_delante'], [])
        self.assertNotContains(r, 'País 3')  # el rival del partido ajeno
        self.assertNotContains(r, 'Marcador')  # sin botones de la Mesa
        self.assertNotContains(r, 'Capitán Uno')  # el plantel no va en la pantalla principal
        self.assertContains(self.ir(self.capi, 'panel:capitan_jugadores'), 'Capitán Uno')  # sino en su propia página

    def test_capitan_sin_equipo_recibe_aviso(self):
        sin_equipo = Usuario.objects.create_user('suelto', password='x')
        sin_equipo.groups.add(Group.objects.get(name=roles.GRUPO_CAPITANES))
        r = self.ir(sin_equipo, 'panel:capitan')
        self.assertContains(r, 'Todavía no tienes un equipo asignado')

    def test_mesa_lista_todos_los_partidos_con_sus_botones(self):
        r = self.ir(self.mesa, 'panel:mesa')
        self.assertEqual(
            {p.pk for p in r.context['proximos']}, {self.propio.pk, self.ajeno.pk},
        )
        # Cada tarjeta lleva a la gestión de su partido
        self.assertContains(r, reverse('panel:partido', args=[self.propio.pk]))
        self.assertContains(r, reverse('panel:partido', args=[self.ajeno.pk]))

    def test_partido_por_definir_no_se_gestiona(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, fecha_hora=timezone.now(), sede='Cancha principal')
        r = self.ir(self.mesa, 'panel:mesa')
        self.assertContains(r, 'Equipos por definir')
        self.assertNotContains(r, reverse('panel:partido', args=[p.pk]))  # sin enlace: no hay a quién gestionar
        r = self.client.get(reverse('panel:partido', args=[p.pk]), follow=True)
        self.assertRedirects(r, reverse('panel:mesa'))
        self.assertContains(r, 'Define los dos equipos')


class RaizTests(TestCase):
    def test_la_raiz_lleva_al_login_del_panel(self):
        r = self.client.get('/')
        self.assertRedirects(r, reverse('panel:entrar'), fetch_redirect_response=False)
