"""Capitán: el plantel, habilitar o inhabilitar jugadores."""

from django.urls import reverse

from torneo.models import Jugador

from .base import CapitanBase


class InhabilitadoPorLaMesaTests(CapitanBase):
    """El capitán ve «Jugador inhabilitado por la Mesa» y no puede levantarlo."""

    def test_su_lista_de_jugadores_lo_dice_con_el_motivo(self):
        self.a1.inhabilitar_por_mesa('roja')
        r = self.client.get(reverse('panel:capitan_jugadores'))
        self.assertContains(r, 'Jugador inhabilitado por la Mesa')
        self.assertContains(r, 'Tarjeta roja')
        self.assertContains(r, 'class="baja"')

    def test_no_hay_boton_para_habilitarlo_pero_si_para_los_demas(self):
        self.a1.inhabilitar_por_mesa('lesion')
        html = self.client.get(reverse('panel:capitan_jugadores')).content.decode()
        self.assertNotIn(reverse('panel:capitan_jugador', args=[self.a1.pk]), html)
        self.assertIn(reverse('panel:capitan_jugador', args=[self.a2.pk]), html)

    def test_aunque_lo_intente_por_la_direccion_no_cambia_nada(self):
        self.a1.inhabilitar_por_mesa('roja')
        r = self.client.post(reverse('panel:capitan_jugador', args=[self.a1.pk]), {'habilitado': '1'}, follow=True)
        self.assertContains(r, 'Solo la Mesa puede retirar la inhabilitación')
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.inhabilitado_por_mesa)
        self.assertTrue(self.a1.habilitado)  # su propio marcador no se tocó

    def test_no_se_puede_convocar_y_su_alineacion_lo_marca(self):
        self.a1.inhabilitar_por_mesa('roja')
        r = self.client.get(self.url)
        self.assertContains(r, 'Jugador inhabilitado por la Mesa')
        self.assertContains(r, f'<select name="a-j{self.a1.id}" disabled')  # no se le puede dar un puesto
        r = self.client.post(self.url, self.datos(a1='titular', a2='titular'), follow=True)
        self.assertEqual(self.convocados_de_a(), {self.a2.id})  # a1 no entró

    def test_cuando_la_mesa_lo_retira_vuelve_a_poder_convocarse(self):
        self.a1.inhabilitar_por_mesa('roja')
        self.a1.retirar_inhabilitacion()
        self.client.post(self.url, self.datos(a1='titular'), follow=True)
        self.assertIn(self.a1.id, self.convocados_de_a())

    def test_si_tambien_lo_marco_el_capitan_sigue_fuera_al_retirar_la_de_la_mesa(self):
        Jugador.objects.filter(pk=self.a1.pk).update(habilitado=False)
        self.a1.refresh_from_db()
        self.a1.inhabilitar_por_mesa('roja')
        self.a1.retirar_inhabilitacion()
        self.assertFalse(self.a1.disponible)
        self.assertEqual(self.a1.inhabilitacion, 'Jugador inhabilitado por su capitán')


class JugadoresTests(CapitanBase):
    def test_inhabilitar_y_habilitar(self):
        url = reverse('panel:capitan_jugador', args=[self.a1.id])
        r = self.client.post(url, {'habilitado': '0'}, follow=True)
        self.assertContains(r, 'quedó inhabilitado')
        self.a1.refresh_from_db()
        self.assertFalse(self.a1.habilitado)
        self.assertContains(self.client.get(reverse('panel:capitan_jugadores')), 'Inhabilitado')
        r = self.client.post(url, {'habilitado': '1'}, follow=True)
        self.assertContains(r, 'habilitado de nuevo')
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.habilitado)

    def test_la_mesa_ve_al_inhabilitado(self):
        self.client.post(reverse('panel:capitan_jugador', args=[self.a1.id]), {'habilitado': '0'})
        self.client.force_login(self.mesa)
        self.assertContains(self.client.get(reverse('panel:inhabilitados')), 'Ana 1')

    def test_no_puede_tocar_a_un_jugador_de_otro_equipo(self):
        r = self.client.post(reverse('panel:capitan_jugador', args=[self.b1.id]), {'habilitado': '0'})
        self.assertEqual(r.status_code, 404)
        self.b1.refresh_from_db()
        self.assertTrue(self.b1.habilitado)

    def test_solo_post_y_solo_capitanes(self):
        self.assertEqual(self.client.get(reverse('panel:capitan_jugador', args=[self.a1.id])).status_code, 405)
        self.client.force_login(self.mesa)
        self.assertEqual(self.client.post(reverse('panel:capitan_jugador', args=[self.a1.id]), {'habilitado': '0'}).status_code, 403)

    def test_next_solo_acepta_rutas_propias(self):
        r = self.client.post(reverse('panel:capitan_jugador', args=[self.a1.id]), {'habilitado': '0', 'next': 'https://malo.example/'})
        self.assertRedirects(r, f'{reverse("panel:capitan_jugadores")}?equipo={self.a.id}')
