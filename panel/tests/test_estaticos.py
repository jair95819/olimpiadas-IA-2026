"""Estilos y scripts del panel, tokens de identidad, cajón del celular y plantillas."""

import posixpath
import re

from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from torneo.models import Alineacion, CambioEnviado, Jugador

from ..estaticos import archivos
from .base import Datos, RAIZ, Usuario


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


class RutasDeLosEstilosTests(TestCase):
    """Cada `url(...)` de un CSS del panel apunta a un archivo que existe: si no, `collectstatic` falla en producción y la imagen no carga en desarrollo."""

    def test_los_url_de_los_estilos_existen(self):
        estaticos = RAIZ / 'panel/static'
        revisados = 0
        for css in sorted(estaticos.rglob('*.css')):
            ruta_estatica = css.relative_to(estaticos).as_posix()  # p. ej. panel/css/04-lamina.css
            if '/vendor/' in ruta_estatica:
                continue
            for destino in re.findall(r"url\(\s*['\"]?([^)'\"#?\s]+)", css.read_text()):
                if destino.startswith(('data:', 'http', '/')):
                    continue
                resuelta = posixpath.normpath(posixpath.join(posixpath.dirname(ruta_estatica), destino))
                self.assertIsNotNone(finders.find(resuelta), f'{ruta_estatica}: url({destino}) apunta a {resuelta}, que no existe')
                revisados += 1
        self.assertGreater(revisados, 3)  # las fuentes y los fondos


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


class PlantillasTests(TestCase):
    def test_ningun_comentario_de_plantilla_ocupa_varias_lineas(self):
        """Django solo entiende `{# … #}` en una línea; para varias hay que usar {% comment %}."""
        from pathlib import Path

        malos = []
        for ruta in sorted((RAIZ / 'panel/templates').rglob('*.html')):
            for n, linea in enumerate(ruta.read_text().splitlines(), 1):
                if '{#' in linea and '#}' not in linea.split('{#', 1)[1]:
                    malos.append(f'{ruta.name}:{n}')
        self.assertEqual(malos, [])
