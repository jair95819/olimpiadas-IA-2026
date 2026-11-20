"""Mesa de Control: la validación de la alineación por escaneo."""

from django.urls import reverse
from django.utils import timezone

from torneo.models import Alineacion, FaseGrupo, Jugador, Partido, VerificacionAlineacion

from .base import MesaBase


class EscanerPantallaTests(MesaBase):
    """La pantalla de Validación: el lector escribe el código y la Mesa ve al instante si el jugador quedó validado."""

    def setUp(self):
        super().setUp()
        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001')
        Jugador.objects.filter(pk=self.a2.pk).update(codigo='U0002')
        Jugador.objects.filter(pk=self.b1.pk).update(dni='70000011')
        self.b2 = Jugador.objects.create(equipo=self.b, nombre='Beto Dos', dorsal=2, dni='70000012')
        self.validacion = reverse('panel:validacion', args=[self.propio.pk])

    def escanear(self, codigo):
        return self.client.post(self.accion, {'accion': 'escanear', 'codigo': codigo, 'next': self.validacion}, follow=True)

    def test_la_pantalla_trae_el_campo_del_lector_y_las_zonas_que_se_actualizan(self):
        r = self.client.get(self.validacion)
        self.assertContains(r, 'Escanea el DNI o el código de estudiante')
        self.assertContains(r, 'data-escaner')
        self.assertContains(r, 'data-escaner-input')
        self.assertNotContains(r, 'autofocus')  # el campo se enfoca con JS, salvo en celulares (abriría el teclado)
        self.assertContains(r, 'data-region="resultado"')
        self.assertContains(r, 'data-region="equipos"')
        self.assertContains(r, 'Esperando el primer escaneo')
        self.assertContains(r, 'Ana Uno')
        self.assertContains(r, '0/2 validados')  # Ana Uno y Ana Dos
        self.assertContains(r, 'Validación')  # la pestaña

    def test_trae_el_boton_de_la_camara_y_su_libreria(self):
        r = self.client.get(self.validacion)
        self.assertContains(r, 'Usar la cámara')
        self.assertContains(r, 'data-camara-panel')
        self.assertContains(r, 'id="camara-video"')
        self.assertContains(r, '/static/panel/vendor/html5-qrcode-2.3.8.min.js')
        # La cámara vive fuera de las zonas que se actualizan con cada lectura.
        html = r.content.decode()
        zona = html[html.index('data-region="resultado"'):]
        self.assertNotIn('data-camara-panel', zona[:zona.index('data-region="equipos"')])
        # Los botones de quitar/reabrir solo cambian las zonas: la cámara no se reinicia.
        self.assertNotContains(r, 'data-rapido class="quitar-validacion"')

    def test_la_libreria_de_la_camara_esta_incluida_y_es_la_que_se_reviso(self):
        import hashlib
        from pathlib import Path

        from django.contrib.staticfiles import finders

        archivo = finders.find('panel/vendor/html5-qrcode-2.3.8.min.js')
        self.assertIsNotNone(archivo)
        sha = hashlib.sha256(Path(archivo).read_bytes()).hexdigest()
        readme = Path(finders.find('panel/vendor/README.md')).read_text()
        self.assertIn(sha, readme)  # si cambia el archivo, hay que revisar y actualizar la nota

    def test_el_codigo_de_estudiante_con_prefijo_se_valida_por_sus_numeros(self):
        Jugador.objects.filter(pk=self.a2.pk).update(codigo='N-20231234')
        self.assertContains(self.escanear('20231234'), 'Ana Dos (País 1, n.º 2) validado.')
        Alineacion.objects.filter(jugador=self.a2).update(validado_en=None)
        self.assertContains(self.escanear('N-20231234'), 'Ana Dos (País 1, n.º 2) validado.')
        self.assertContains(self.escanear('N-20231235'), 'no coincide con ningún jugador')

    def test_validar_a_un_jugador(self):
        r = self.escanear('70000001')
        self.assertContains(r, 'data-resultado="success"')
        self.assertContains(r, 'Ana Uno (País 1, n.º 1) validado.')
        self.assertContains(r, '1/2 validados')
        self.assertContains(r, 'Últimos validados')
        self.assertTrue(self.releer().alineacion.get(jugador=self.a1).validado)

    def test_por_codigo_de_estudiante(self):
        self.assertContains(self.escanear('U0002'), 'Ana Dos (País 1, n.º 2) validado.')

    def test_uno_tras_otro_hasta_completar_la_alineacion(self):
        self.escanear('70000001')
        r = self.escanear('U0002')
        self.assertContains(r, 'La alineación de País 1 está completa: lista para jugar.')
        self.assertContains(r, 'Alineación validada')
        self.assertTrue(VerificacionAlineacion.objects.filter(equipo=self.a).exists())
        self.assertNotContains(r, 'Las dos alineaciones están validadas')
        r = self.escanear('70000011')
        self.assertContains(r, 'Las dos alineaciones están validadas')
        self.assertContains(self.client.get(self.url), 'Iniciar partido')  # ya inicia directo

    def test_leer_otra_vez_no_falla(self):
        self.escanear('70000001')
        self.assertContains(self.escanear('70000001'), 'ya estaba validado')

    def test_un_jugador_fuera_de_la_alineacion_no_ingresa(self):
        r = self.escanear('70000012')
        self.assertContains(r, 'data-resultado="error"')
        self.assertContains(r, 'Beto Dos (País 2) es del plantel, pero no está en la alineación enviada')
        self.assertContains(r, 'capitán debe ajustar')
        self.assertFalse(Alineacion.objects.filter(partido=self.propio, jugador=self.b2).exists())

    def test_un_codigo_desconocido_o_vacio(self):
        self.assertContains(self.escanear('55555555'), 'no coincide con ningún jugador')
        self.assertContains(self.escanear('   '), 'Escanea o escribe')
        self.assertFalse(Alineacion.objects.filter(validado_en__isnull=False).exists())

    def test_los_sin_dni_ni_codigo_se_marcan(self):
        Jugador.objects.filter(pk=self.a2.pk).update(codigo=None)
        r = self.client.get(self.validacion)
        self.assertContains(r, 'Sin DNI ni código')
        self.assertContains(r, '1 sin DNI ni código')

    def test_quitar_la_validacion_de_un_jugador(self):
        self.escanear('70000001')
        r = self.client.post(self.accion, {'accion': 'quitar_validacion', 'jugador': self.a1.id, 'next': self.validacion}, follow=True)
        self.assertContains(r, 'Se quitó la validación de Ana Uno')
        self.assertFalse(self.releer().alineacion.get(jugador=self.a1).validado)

    def test_no_se_quita_la_validacion_a_un_jugador_de_otro_partido(self):
        ajeno = Jugador.objects.create(equipo=self.c, nombre='Ajeno', dorsal=1)
        r = self.client.post(self.accion, {'accion': 'quitar_validacion', 'jugador': ajeno.id})
        self.assertEqual(r.status_code, 404)

    def test_reabrir_la_alineacion(self):
        self.escanear('70000001')
        self.escanear('U0002')
        r = self.client.post(self.accion, {'accion': 'quitar_verificacion', 'lado': 'A', 'next': self.validacion}, follow=True)
        self.assertContains(r, 'reabierta: hay que volver a escanear')
        self.assertFalse(VerificacionAlineacion.objects.exists())
        self.assertFalse(Alineacion.objects.filter(validado_en__isnull=False).exists())

    def test_el_capitan_ve_quien_esta_validado_y_no_puede_cambiarlo(self):
        self.escanear('70000001')
        self.client.force_login(self.capi)
        url = reverse('panel:capitan_partido', args=[self.propio.pk])
        r = self.client.get(url)
        self.assertContains(r, '✓ Validado')
        self.assertContains(r, '1/2 validados')
        self.assertContains(r, f'<select name="a-j{self.a1.id}" disabled')
        r = self.client.post(url, {f'a-j{self.a1.id}': '', f'a-j{self.a2.id}': 'titular', f'a-j{self.jugador.id}': ''}, follow=True)
        self.assertTrue(self.releer().alineacion.filter(jugador=self.a1).exists())  # no pudo sacarlo

    def test_el_capitan_no_escanea(self):
        self.client.force_login(self.capi)
        self.assertEqual(self.client.post(self.accion, {'accion': 'escanear', 'codigo': '70000001'}).status_code, 403)
        self.assertEqual(self.client.get(self.validacion).status_code, 403)

    def test_el_dni_no_sale_en_pantalla_ni_en_el_api_publico(self):
        self.escanear('70000001')
        html = self.client.get(self.validacion).content.decode()
        self.assertNotIn('70000001', html.replace('value="70000001"', ''))
        publico = self.client.get(reverse('partido-detail', args=[self.propio.pk])).content.decode()
        for secreto in ('70000001', 'U0002', 'dni', 'codigo', 'validado'):
            self.assertNotIn(secreto, publico)

    def test_la_barra_y_la_lista_cuentan_las_alineaciones_validadas(self):
        self.escanear('70000001')
        self.escanear('U0002')
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Alineaciones 1/2 validadas')

    def test_partido_sin_equipos_no_tiene_validacion(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, fecha_hora=timezone.now())
        r = self.client.get(reverse('panel:validacion', args=[p.pk]), follow=True)
        self.assertRedirects(r, reverse('panel:mesa'))
