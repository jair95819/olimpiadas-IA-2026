"""El admin de Django con la identidad del Livescore: barra superior, barra lateral, filtros y tablas en el celular."""

import re

from django.urls import reverse

from .base import Datos, RAIZ, Usuario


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
