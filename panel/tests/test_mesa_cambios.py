"""Mesa de Control: el buzón de cambios que envían los capitanes."""

from django.urls import reverse

from torneo.models import Alineacion, CambioEnviado, Jugador

from .base import MesaBase


class CambiosPantallaTests(MesaBase):
    def setUp(self):
        super().setUp()
        self.a3 = Jugador.objects.create(equipo=self.a, nombre='Ana Tres', dorsal=3)
        Alineacion.objects.create(partido=self.propio, jugador=self.a3, titular=False)
        self.cambio = CambioEnviado.objects.create(partido=self.propio, equipo=self.a, sale=self.a1, entra=self.a3)

    def test_la_barra_y_la_lista_avisan_del_cambio_pendiente(self):
        r = self.client.get(reverse('panel:mesa'))
        self.assertContains(r, 'class="insignia"')
        self.assertContains(r, '1 cambio por registrar')
        self.assertContains(self.client.get(reverse('panel:cambios')), 'Ana Tres')  # el detalle está en el buzón

    def test_registrarlo_desde_el_buzon(self):
        self.hacer('iniciar')
        r = self.client.post(
            self.accion, {'accion': 'cambio_registrar', 'cambio': self.cambio.id, 'next': reverse('panel:cambios')}, follow=True,
        )
        self.assertContains(r, 'registrado')
        self.cambio.refresh_from_db()
        self.assertEqual(self.cambio.estado, 'registrado')
        self.assertEqual(self.releer().detalle['incidencias'][0]['entra'], self.a3.id)
        self.assertNotContains(self.client.get(reverse('panel:mesa')), 'class="insignia"')  # ya no hay pendientes

    def test_registrarlo_desde_la_pantalla_del_partido_y_descartar(self):
        self.hacer('iniciar')
        self.assertContains(self.client.get(self.url), 'Cambios por registrar')
        self.hacer('cambio_descartar', cambio=self.cambio.id)
        self.cambio.refresh_from_db()
        self.assertEqual(self.cambio.estado, 'descartado')
        self.assertNotContains(self.client.get(self.url), 'Cambios por registrar')

    def test_sin_el_partido_en_vivo_no_se_registra(self):
        r = self.hacer('cambio_registrar', cambio=self.cambio.id)
        self.assertContains(r, 'inícialo primero')
        self.cambio.refresh_from_db()
        self.assertEqual(self.cambio.estado, 'pendiente')

    def test_un_cambio_de_otro_partido_no_se_toca(self):
        b2 = Jugador.objects.create(equipo=self.b, nombre='Beto Dos', dorsal=2)
        for j in (self.b1, b2):
            Alineacion.objects.create(partido=self.ajeno, jugador=j)
        ajeno = CambioEnviado.objects.create(partido=self.ajeno, equipo=self.b, sale=self.b1, entra=b2)
        self.hacer('iniciar')
        # Se pide por la URL de otro partido: no lo encuentra ahí, y no se toca.
        r = self.client.post(self.accion, {'accion': 'cambio_descartar', 'cambio': ajeno.id})
        self.assertEqual(r.status_code, 404)
        ajeno.refresh_from_db()
        self.assertEqual(ajeno.estado, 'pendiente')
