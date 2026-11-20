import re
from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from torneo.models import Alineacion, CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido
from torneo.tests import crear_equipo

from . import roles
from .estaticos import archivos
from .models import Capitan

Usuario = get_user_model()
RAIZ = Path(__file__).resolve().parent.parent


class Datos(TestCase):
    """Un torneo mínimo y un usuario de cada rol."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_superuser('admin', password='x')
        cls.mesa = Usuario.objects.create_user('mesa', password='x')
        cls.mesa.groups.add(Group.objects.get(name=roles.GRUPO_MESA))
        cls.capi = Usuario.objects.create_user('capi', password='x')
        cls.sin_rol = Usuario.objects.create_user('nadie', password='x')

        cls.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        cls.fase = FaseGrupo.objects.create(disciplina=cls.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        cls.a, cls.b, cls.c = (crear_equipo(cls.futbol, n) for n in (1, 2, 3))
        cls.propio = Partido.objects.create(fase_grupo=cls.fase, equipo_a=cls.a, equipo_b=cls.b, fecha_hora=timezone.now())
        cls.ajeno = Partido.objects.create(fase_grupo=cls.fase, equipo_a=cls.b, equipo_b=cls.c, fecha_hora=timezone.now())
        cls.jugador = Jugador.objects.create(equipo=cls.a, nombre='Capitán Uno', dorsal=10)
        Capitan.objects.create(usuario=cls.capi, equipo=cls.a)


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
        self.assertContains(r, 'Usuario o contraseña incorrectos')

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


class AdminTemaTests(Datos):
    def test_el_admin_usa_el_tema_de_las_olimpiadas(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('admin:index'))
        self.assertContains(r, 'panel/tokens.css')
        self.assertContains(r, 'panel/admin.css')
        self.assertContains(r, 'Olimpiadas 2026')
        self.assertContains(r, reverse('panel:mesa'))  # camino a la Mesa
        self.assertNotContains(r, 'dark_mode.css')  # sin modo oscuro: el público es claro

    def barra(self):
        """Las dos piezas del menú del admin, como HTML: la barra lateral (apps) y el perfil de la barra superior."""
        self.client.force_login(self.admin)
        html = self.client.get(reverse('admin:index')).content.decode()
        nav = re.search(r'<nav class="menu-lateral".*?</nav>', html, re.S).group(0)
        perfil = re.search(r'<div class="menu-item perfil-admin">.*?</ul>', html, re.S).group(0)
        return html, nav, perfil

    def test_la_barra_superior_solo_tiene_la_marca_y_el_perfil(self):
        html, nav, perfil = self.barra()
        cabecera = re.search(r'<header id="header">.*?</header>', html, re.S).group(0)
        self.assertIn('id="site-name"', cabecera)  # logo y título
        self.assertIn('perfil-admin', cabecera)
        self.assertNotIn('menu-lateral', cabecera)
        self.assertNotIn('class="menu-admin"', html)  # ya no hay menú de apps arriba
        # La barra lateral queda fuera de la cabecera, antes del contenido.
        self.assertLess(html.index('class="lateral"'), html.index('id="content-start"'))
        self.assertGreater(html.index('class="lateral"'), html.index('</header>'))

    def test_las_apps_van_en_la_barra_lateral(self):
        html, nav, _ = self.barra()
        self.assertLess(nav.index('Torneo'), nav.index('Panel de acceso'))  # en este orden
        for modelo in ('Partidos', 'Equipos', 'Jugadores', 'Países', 'Ciclos', 'Disciplinas', 'Fases / grupos', 'Capitanes'):
            self.assertIn(modelo, nav)
        self.assertLess(nav.index('Partidos'), nav.index('Equipos'))  # lo más usado primero
        self.assertIn(reverse('admin:torneo_partido_add'), nav)  # y el «+» para añadir
        self.assertIn(reverse('panel:mesa'), nav)
        self.assertNotIn('id="nav-sidebar"', html)  # no la de Django: la barra lateral es propia

    def test_la_barra_lateral_resalta_la_pagina_actual(self):
        self.client.force_login(self.admin)
        lista = reverse('admin:torneo_partido_changelist')
        for ruta in (lista, reverse('admin:torneo_partido_add')):
            html = self.client.get(ruta).content.decode()
            nav = re.search(r'<nav class="menu-lateral".*?</nav>', html, re.S).group(0)
            self.assertEqual(nav.count('aria-current="page"'), 1)
            self.assertIn(f'href="{lista}" aria-current="page">Partidos', nav)

    def test_sin_sesion_el_login_del_admin_no_trae_barra_lateral(self):
        html = self.client.get(reverse('admin:login')).content.decode()
        self.assertNotIn('class="lateral"', html)

    def test_usuarios_y_grupos_van_en_la_barra_lateral(self):
        _, nav, _ = self.barra()
        self.assertNotIn('Autenticación', nav)  # no salen como app, sino bajo «Cuentas»
        self.assertLess(nav.index('Panel de acceso'), nav.index('Cuentas'))
        self.assertLess(nav.index('Cuentas'), nav.index('Mesa de Control'))
        for ruta in (reverse('admin:auth_user_changelist'), reverse('admin:auth_group_changelist'),
                     reverse('admin:auth_user_add'), reverse('admin:auth_group_add')):  # la lista y el «+»
            self.assertIn(ruta, nav)

    def test_el_perfil_solo_sirve_para_ver_mi_perfil_y_salir(self):
        _, _, perfil = self.barra()
        yo = reverse('admin:auth_user_change', args=[self.admin.pk])
        self.assertIn(f'class="perfil-enlace" href="{yo}"', perfil)  # un clic: mi perfil
        self.assertIn(f'<a href="{yo}">Mi perfil</a>', perfil)
        self.assertIn(reverse('admin:logout'), perfil)
        self.assertIn('Administrador', perfil)
        for fuera in (reverse('admin:auth_user_changelist'), reverse('admin:auth_group_changelist'), reverse('admin:password_change')):
            self.assertNotIn(f'href="{fuera}"', perfil)  # exacto: la lista de usuarios es prefijo de la ficha propia
        for fuera in ('Usuarios', 'Grupos', 'Cambiar contraseña'):
            self.assertNotIn(fuera, perfil)

    def test_la_barra_lateral_resalta_usuarios(self):
        self.client.force_login(self.admin)
        html = self.client.get(reverse('admin:auth_user_changelist')).content.decode()
        nav = re.search(r'<nav class="menu-lateral".*?</nav>', html, re.S).group(0)
        self.assertIn(f'href="{reverse("admin:auth_user_changelist")}" aria-current="page">Usuarios', nav)

    def test_la_barra_solo_ofrece_lo_que_el_usuario_puede(self):
        from django.contrib.auth.models import Permission

        limitado = Usuario.objects.create_user('limitado', password='x', is_staff=True)
        limitado.user_permissions.add(Permission.objects.get(codename='view_partido'))
        self.client.force_login(limitado)
        html = self.client.get(reverse('admin:index')).content.decode()
        nav = re.search(r'<nav class="menu-lateral".*?</nav>', html, re.S).group(0)
        self.assertIn('Partidos', nav)
        self.assertNotIn('Equipos', nav)
        self.assertNotIn('Panel de acceso', nav)
        self.assertNotIn('Cuentas', nav)  # sin permiso sobre usuarios ni grupos
        self.assertNotIn(reverse('admin:torneo_partido_add'), nav)  # solo puede ver
        self.assertNotIn(reverse('panel:mesa'), nav)  # la Mesa no es suya
        # Sin permiso sobre usuarios, «mi perfil» lleva a cambiar la contraseña, no a un 403.
        self.assertIn(f'class="perfil-enlace" href="{reverse("admin:password_change")}"', html)

    def test_el_admin_trae_el_script_que_etiqueta_las_tablas_del_celular(self):
        from django.contrib.staticfiles import finders

        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('admin:torneo_partido_changelist')), '/static/panel/admin-movil.js')
        self.assertIsNotNone(finders.find('panel/admin-movil.js'))

    def test_el_css_del_admin_acomoda_las_tablas_en_el_celular(self):
        """Bajo 768px las filas de las listas y de los inlines en tabla son tarjetas con la etiqueta de cada columna
        (que pone admin-movil.js) y el botón «Añadir» deja lugar a su ícono. Lo visual se revisa en el navegador."""
        from pathlib import Path

        css = (RAIZ / 'panel/static/panel/admin.css').read_text()
        self.assertIn('@media (max-width: 767px)', css)
        for pieza in ('#result_list tbody tr', 'td[data-etiqueta]::before', '.tabular.inline-related tr.form-row', '.object-tools a.addlink:link'):
            self.assertIn(pieza, css)
        js = (RAIZ / 'panel/static/panel/admin-movil.js').read_text()
        self.assertIn("'#result_list, .tabular.inline-related table'", js)
        self.assertTrue(Path(RAIZ / 'panel/static/panel/admin-movil.js').exists())

    def test_el_filtro_por_fecha_va_en_espanol_y_con_pastillas(self):
        """Django lo pinta en inglés («Filter by») y como texto suelto: la plantilla propia lo traduce y lo marca para el CSS."""
        self.client.force_login(self.admin)
        html = self.client.get(reverse('admin:torneo_partido_changelist')).content.decode()
        filtro = re.search(r'<nav class="toplinks".*?</nav>', html, re.S).group(0)
        self.assertIn('Filtrar por fecha hora', filtro)
        self.assertNotIn('Filter by', html)
        self.assertIn('class="toplinks-titulo"', filtro)
        self.assertIn('#changelist .toplinks a', (RAIZ / 'panel/static/panel/admin.css').read_text())

    def test_la_barra_de_acciones_va_en_espanol(self):
        """Django deja sin traducir «Run» y «- Select an option -»: los pone `locale/es` (LOCALE_PATHS)."""
        self.client.force_login(self.admin)
        html = self.client.get(reverse('admin:torneo_partido_changelist')).content.decode()
        acciones = re.search(r'<div class="actions">.*?</div>', html, re.S).group(0)
        self.assertIn('Ejecutar', acciones)
        self.assertIn('- Elige una opción -', acciones)
        self.assertNotIn('Run', acciones)
        self.assertNotIn('Select an option', acciones)
        self.assertTrue((RAIZ / 'locale/es/LC_MESSAGES/django.mo').exists())  # compilado y en el repo

    def test_el_login_del_admin_tambien_lleva_el_tema(self):
        self.assertContains(self.client.get(reverse('admin:login')), 'panel/admin.css')

    def test_ficha_de_usuario_pide_los_equipos_que_capitanea(self):
        self.client.force_login(self.admin)
        r = self.client.get(reverse('admin:auth_user_change', args=[self.capi.pk]))
        self.assertContains(r, 'Equipos que capitanea')


class EstaticosDelPanelTests(TestCase):
    """El panel carga un CSS por tema y un módulo de JS por tema: nada se queda sin cargar y el orden de los estilos (la cascada) es el de los números."""

    def test_la_plantilla_carga_todos_los_css_en_orden(self):
        plantilla = (RAIZ / 'panel/templates/panel/_estilos.html').read_text()
        cargados = re.findall(r"static 'panel/css/([^']+)'", plantilla)
        self.assertEqual(cargados, [p.name for p in archivos('css')])  # ni falta ni sobra ninguno, y van en orden

    def test_los_css_llevan_numero_y_estan_en_la_pagina(self):
        for p in archivos('css'):
            self.assertRegex(p.name, r'^\d\d-[a-z-]+\.css$')
        self.client.force_login(self.admin if hasattr(self, 'admin') else Usuario.objects.create_superuser('a', password='x'))
        html = self.client.get(reverse('panel:mesa')).content.decode()
        self.assertIn('/static/panel/css/01-base.css', html)
        self.assertLess(html.index('01-base.css'), html.index('22-inhabilitados.css'))

    def test_el_js_es_un_modulo_y_se_carga_una_vez(self):
        usuario = Usuario.objects.create_superuser('b', password='x')
        self.client.force_login(usuario)
        html = self.client.get(reverse('panel:mesa')).content.decode()
        self.assertIn('<script type="module" src="/static/panel/js/panel.js"></script>', html)
        self.assertNotIn('/static/panel/panel.js', html)

    def test_cada_modulo_de_js_lo_importa_alguien(self):
        importados = set()
        for p in archivos('js'):
            importados |= set(re.findall(r"from '\./([a-z]+)\.js'", p.read_text()))
        modulos = {p.stem for p in archivos('js')} - {'panel'}
        self.assertEqual(modulos - importados, set(), 'Hay módulos que nadie importa.')

    def test_ya_no_existen_los_archivos_monoliticos(self):
        self.assertFalse((RAIZ / 'panel/static/panel/panel.css').exists())
        self.assertFalse((RAIZ / 'panel/static/panel/panel.js').exists())


class IdentidadTests(TestCase):
    """El panel y el admin copian los tokens del Livescore: si el público cambia un color, estos tests lo dicen."""

    @staticmethod
    def tokens(ruta):
        css = (RAIZ / ruta).read_text()
        raiz = re.search(r':root\s*\{(.*?)\n\}', css, re.S).group(1)
        # Quita comentarios y se queda con las declaraciones `--nombre: valor;`
        raiz = re.sub(r'/\*.*?\*/', '', raiz, flags=re.S)
        return {n: v.strip() for n, v in re.findall(r'(--[\w-]+)\s*:\s*([^;]+);', raiz)}

    def test_los_tokens_del_panel_son_los_del_livescore(self):
        publico = self.tokens('frontend/app/estilos/01-tokens-y-base.css')
        panel = self.tokens('panel/static/panel/tokens.css')
        # Las rutas de imagen cambian de lugar (/brand/... vs ../brand/...); el resto debe ser idéntico.
        sin_rutas = {n: v for n, v in panel.items() if 'url(' not in v}
        for nombre, valor in sin_rutas.items():
            with self.subTest(nombre):
                self.assertEqual(publico.get(nombre), valor)
        faltan = {n for n, v in publico.items() if 'url(' not in v} - sin_rutas.keys()
        self.assertEqual(faltan, set(), 'El panel no copió estos tokens del Livescore.')


class CajonDelCelularTests(Datos):
    """Bajo 900px (1000px en el admin) las opciones pasan a un cajón lateral con una hamburguesa, como en el Livescore."""

    def cajon(self, usuario, nombre='panel:inicio'):
        self.client.force_login(usuario)
        html = self.client.get(reverse(nombre), follow=True).content.decode()
        barra = re.search(r'<nav class="menu".*?</nav>', html, re.S)
        cajon = re.search(r'<aside id="cajon".*?</aside>', html, re.S)
        return html, barra and barra.group(0), cajon.group(0)

    def test_trae_el_boton_y_el_cajon_cerrado(self):
        html, _, cajon = self.cajon(self.mesa)
        self.assertIn('class="burger"', html)
        self.assertIn('aria-controls="cajon"', html)
        self.assertIn('aria-expanded="false"', html)
        self.assertIn('data-cajon-abrir', html)
        self.assertIn('class="cajon-fondo" hidden', html)
        self.assertIn('hidden>', cajon.split('>')[0] + '>')  # el <aside> arranca oculto
        self.assertIn('/static/panel/cajon.js', html)
        self.assertIn('/static/panel/cajon.css', html)

    def test_la_mesa_ve_en_el_cajon_lo_mismo_que_en_la_barra(self):
        _, barra, cajon = self.cajon(self.mesa)
        for texto in ('Partidos', 'Cambios', 'Inhabilitados', 'Competición'):
            self.assertIn(texto, barra)
            self.assertIn(texto, cajon)
        for texto in ('Mi equipo', 'Jugadores', 'Resultados', 'Administración'):
            self.assertNotIn(texto, cajon)
        self.assertIn('mesa', cajon)
        self.assertIn('Mesa de Control', cajon)  # quién está dentro y con qué rol

    def test_el_capitan_ve_los_suyos(self):
        _, barra, cajon = self.cajon(self.capi)
        for texto in ('Mi equipo', 'Jugadores', 'Resultados', 'Competición'):  # los mismos en la barra y en el cajón
            self.assertIn(texto, cajon)
            self.assertIn(texto, barra)
        for texto in ('Cambios', 'Inhabilitados', 'Administración'):
            self.assertNotIn(texto, cajon)

    def test_el_administrador_ve_tambien_la_administracion(self):
        _, _, cajon = self.cajon(self.admin, 'panel:mesa')
        for texto in ('Partidos', 'Cambios', 'Inhabilitados', 'Administración'):
            self.assertIn(texto, cajon)

    def test_los_menus_del_panel_solo_traen_salir_no_cambiar_la_clave(self):
        for usuario in (self.mesa, self.capi, self.admin):
            html, _, cajon = self.cajon(usuario, 'panel:mesa' if usuario != self.capi else 'panel:inicio')
            self.assertIn(f'action="{reverse("panel:salir")}"', cajon)
            self.assertIn('Salir', cajon)
            self.assertNotIn('Cambiar contraseña', html)  # ni en el cajón ni en el menú de la cuenta
            self.assertNotIn(f'href="{reverse("panel:clave")}"', html)
            perfil = re.search(r'<div class="menu-item perfil">.*?</ul>', html, re.S).group(0)
            self.assertIn('Salir', perfil)
            self.assertNotIn('<a ', perfil)  # el desplegable ya no lleva a ninguna otra página

    def test_los_cambios_por_registrar_salen_tambien_en_el_cajon(self):
        a1 = Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=1)
        a2 = Jugador.objects.create(equipo=self.a, nombre='Dos', dorsal=2)
        Alineacion.objects.create(partido=self.propio, jugador=a1)
        Alineacion.objects.create(partido=self.propio, jugador=a2, titular=False)
        CambioEnviado.objects.create(partido=self.propio, equipo=self.a, sale=a1, entra=a2)
        _, barra, cajon = self.cajon(self.mesa)
        self.assertIn('class="insignia"', barra)
        self.assertIn('class="insignia"', cajon)

    def test_sin_sesion_no_hay_boton_ni_cajon(self):
        html = self.client.get(reverse('panel:entrar')).content.decode()
        self.assertNotIn('class="burger"', html)
        self.assertNotIn('id="cajon"', html)

    def test_los_archivos_del_cajon_existen(self):
        from django.contrib.staticfiles import finders

        for archivo in ('panel/cajon.js', 'panel/cajon.css'):
            self.assertIsNotNone(finders.find(archivo), archivo)

    def test_el_admin_trae_su_cajon_con_apps_modelos_y_cuenta(self):
        self.client.force_login(self.admin)
        html = self.client.get(reverse('admin:index')).content.decode()
        cajon = re.search(r'<aside id="cajon".*?</aside>', html, re.S).group(0)
        self.assertIn('data-cajon-desde="1000"', html)
        self.assertIn('/static/panel/cajon.js', html)
        for texto in ('Torneo', 'Panel de acceso', 'Partidos', 'Equipos', 'Capitanes', 'Mesa de Control', 'Mi perfil', 'Cuentas', 'Usuarios', 'Grupos', 'Salir'):
            self.assertIn(texto, cajon)
        self.assertNotIn('Autenticación', cajon)  # usuarios y grupos van bajo «Cuentas», como en la barra lateral
        self.assertNotIn('Cambiar contraseña', cajon)  # «Mi cuenta» es solo perfil y salir, como el perfil de la barra
        self.assertIn(reverse('admin:torneo_partido_add'), cajon)  # el «+» de añadir
        self.assertIn(f'action="{reverse("admin:logout")}"', cajon)

    def test_el_cajon_del_admin_solo_ofrece_lo_que_el_usuario_puede(self):
        from django.contrib.auth.models import Permission

        limitado = Usuario.objects.create_user('limitado', password='x', is_staff=True)
        limitado.user_permissions.add(Permission.objects.get(codename='view_partido'))
        self.client.force_login(limitado)
        html = self.client.get(reverse('admin:index')).content.decode()
        cajon = re.search(r'<aside id="cajon".*?</aside>', html, re.S).group(0)
        self.assertIn('Partidos', cajon)
        self.assertNotIn('Equipos', cajon)
        self.assertNotIn('Mesa de Control', cajon)
        self.assertNotIn(reverse('admin:torneo_partido_add'), cajon)
