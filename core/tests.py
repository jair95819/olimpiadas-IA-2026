"""Lo que hace falta para producción: el ping de salud, los estáticos con versión y el Administrador de arranque."""

import os
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.templatetags.static import static
from django.test import TestCase, override_settings

Usuario = get_user_model()


class SaludTests(TestCase):
    def test_responde_ok_sin_sesion_ni_base(self):
        r = self.client.get('/healthz/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, b'ok')
        self.assertIn('no-cache', r['Cache-Control'])

    def test_acepta_head_para_los_monitores(self):
        self.assertEqual(self.client.head('/healthz/').status_code, 200)

    def test_no_acepta_escrituras(self):
        self.assertEqual(self.client.post('/healthz/').status_code, 405)

    def test_no_toca_la_base(self):
        with self.assertNumQueries(0):
            self.client.get('/healthz/')


class EstaticosVersionadosTests(TestCase):
    def test_sin_collectstatic_se_sirve_el_nombre_de_siempre(self):
        with override_settings(STORAGES={
            'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
            'staticfiles': {'BACKEND': 'core.storage.EstaticosVersionados'},
        }):
            self.assertEqual(static('panel/js/panel.js'), '/static/panel/js/panel.js')
            self.assertEqual(static('banderas/portugal.webp'), '/static/banderas/portugal.webp')
            self.assertEqual(static('no/existe.png'), '/static/no/existe.png')  # una ruta mala no tumba la página


class AsegurarAdminTests(TestCase):
    def correr(self, **entorno):
        salida = StringIO()
        with mock.patch.dict(os.environ, entorno, clear=False):
            call_command('asegurar_admin', stdout=salida)
        return salida.getvalue()

    def test_crea_al_administrador_la_primera_vez(self):
        self.correr(ADMIN_USERNAME='jefe', ADMIN_PASSWORD='clave-de-prueba-123')
        u = Usuario.objects.get(username='jefe')
        self.assertTrue(u.is_superuser)
        self.assertTrue(u.check_password('clave-de-prueba-123'))

    def test_si_ya_existe_no_lo_toca_ni_le_cambia_la_clave(self):
        self.correr(ADMIN_USERNAME='jefe', ADMIN_PASSWORD='primera-clave-123')
        self.correr(ADMIN_USERNAME='jefe', ADMIN_PASSWORD='otra-clave-456')
        self.assertEqual(Usuario.objects.filter(username='jefe').count(), 1)
        self.assertTrue(Usuario.objects.get(username='jefe').check_password('primera-clave-123'))

    def test_sin_variables_no_crea_nada(self):
        mensaje = self.correr(ADMIN_USERNAME='', ADMIN_PASSWORD='')
        self.assertFalse(Usuario.objects.exists())
        self.assertIn('no se crea', mensaje)

    def test_no_escribe_la_contrasena_en_la_salida(self):
        self.assertNotIn('clave-secreta-789', self.correr(ADMIN_USERNAME='jefe', ADMIN_PASSWORD='clave-secreta-789'))
