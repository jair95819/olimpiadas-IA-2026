"""Capitán: la alineación y los cambios de cada partido."""

from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido
from torneo.tests.base import crear_equipo

from ..models import Capitan
from .base import CapitanBase, Usuario


class AlineacionDelCapitanTests(CapitanBase):
    def test_la_pantalla_trae_solo_a_sus_jugadores(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'Mi alineación')
        for j in (self.a1, self.a2, self.a3):
            self.assertContains(r, f'name="a-j{j.id}"')
        self.assertNotContains(r, f'name="a-j{self.b1.id}"')

    def test_guarda_la_alineacion_de_su_equipo(self):
        r = self.client.post(self.url, self.datos(a1='titular', a2='titular', a3='suplente'), follow=True)
        self.assertContains(r, 'Alineación guardada')
        self.assertEqual(self.convocados_de_a(), {self.a1.id, self.a2.id, self.a3.id})
        self.assertEqual(set(self.releer().alineacion.filter(titular=False).values_list('jugador_id', flat=True)), {self.a3.id})

    def test_se_puede_cambiar_mientras_no_este_verificada(self):
        self.client.post(self.url, self.datos(a1='titular', a2='titular'))
        self.client.post(self.url, self.datos(a1='suplente', a3='titular'))
        self.assertEqual(self.convocados_de_a(), {self.a1.id, self.a3.id})

    def test_no_toca_la_alineacion_del_rival(self):
        Alineacion.objects.create(partido=self.propio, jugador=self.b1)
        self.client.post(self.url, self.datos(a1='titular'))
        self.assertEqual(set(self.releer().alineacion.filter(jugador__equipo=self.b).values_list('jugador_id', flat=True)), {self.b1.id})
        # Aunque mande campos del rival, no se aplican.
        self.client.post(self.url, {**self.datos(a1='titular'), f'a-j{self.b2.id}': 'titular', f'a-j{self.b1.id}': ''})
        self.assertEqual(set(self.releer().alineacion.filter(jugador__equipo=self.b).values_list('jugador_id', flat=True)), {self.b1.id})

    def test_un_jugador_inhabilitado_no_se_convoca(self):
        self.a2.habilitado = False
        self.a2.save()
        r = self.client.get(self.url)
        self.assertContains(r, 'Inhabilitado')
        self.assertContains(r, f'<select name="a-j{self.a2.id}" disabled')
        self.client.post(self.url, self.datos(a1='titular', a2='titular'))
        self.assertEqual(self.convocados_de_a(), {self.a1.id})

    def test_verificada_ya_no_se_puede_cambiar(self):
        self.client.post(self.url, self.datos(a1='titular'))
        gestion.verificar(self.releer(), self.a, self.mesa)
        r = self.client.get(self.url)
        self.assertContains(r, 'Validada')
        self.assertContains(r, 'Ya no se puede cambiar')
        self.assertNotContains(r, 'Guardar alineación')
        r = self.client.post(self.url, self.datos(a1='suplente', a2='titular'), follow=True)
        self.assertContains(r, 'Alineación validada')
        self.assertEqual(self.convocados_de_a(), {self.a1.id})
        self.assertTrue(self.releer().alineacion.get(jugador=self.a1).titular)

    def test_la_mesa_quita_la_verificacion_y_el_capitan_vuelve_a_poder(self):
        self.client.post(self.url, self.datos(a1='titular'))
        gestion.verificar(self.releer(), self.a, self.mesa)
        gestion.quitar_verificacion(self.releer(), self.a)
        self.client.post(self.url, self.datos(a1='titular', a2='suplente'))
        self.assertEqual(self.convocados_de_a(), {self.a1.id, self.a2.id})

    def test_la_verificacion_del_rival_no_lo_bloquea(self):
        Alineacion.objects.create(partido=self.propio, jugador=self.b1)
        gestion.verificar(self.releer(), self.b, self.mesa)
        self.client.post(self.url, self.datos(a1='titular'))
        self.assertEqual(self.convocados_de_a(), {self.a1.id})

    def test_terminado_ya_no_se_edita(self):
        Partido.objects.filter(pk=self.propio.pk).update(estado='finalizado')
        r = self.client.post(self.url, self.datos(a1='titular'), follow=True)
        self.assertContains(r, 'Partido terminado')
        self.assertEqual(self.convocados_de_a(), set())

    def test_quien_tiene_incidencias_no_sale_de_la_alineacion(self):
        Alineacion.objects.create(partido=self.propio, jugador=self.a1)
        Partido.objects.filter(pk=self.propio.pk).update(estado='en_vivo')
        gestion.agregar_incidencia(self.releer(), 'A', 'GOL', jugador=self.a1.id, minuto=5)
        r = self.client.post(self.url, self.datos(a2='titular'), follow=True)  # intenta quitar a A1
        self.assertContains(r, 'tiene incidencias')
        self.assertEqual(self.convocados_de_a(), {self.a1.id})

    def test_el_estado_se_ve_en_la_pantalla(self):
        self.assertContains(self.client.get(self.url), 'Sin registrar')
        self.client.post(self.url, self.datos(a1='titular'))
        self.assertContains(self.client.get(self.url), '0/1 validados')

    def test_no_es_su_partido(self):
        r = self.client.get(reverse('panel:capitan_partido', args=[self.ajeno.pk]))
        self.assertEqual(r.status_code, 404)
        r = self.client.post(reverse('panel:capitan_partido', args=[self.ajeno.pk]), {})
        self.assertEqual(r.status_code, 404)

    def test_otro_capitan_no_puede_con_este_partido(self):
        otro = Usuario.objects.create_user('otro', password='x')
        Capitan.objects.create(usuario=otro, equipo=self.c)
        self.client.force_login(otro)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_la_mesa_y_los_sin_rol_no_entran(self):
        for usuario in (self.mesa, self.sin_rol):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(self.url).status_code, 403)


class CambiosDelCapitanTests(CapitanBase):
    def setUp(self):
        super().setUp()
        self.client.post(self.url, self.datos(a1='titular', a2='titular', a3='suplente'))
        self.envio = reverse('panel:capitan_cambio', args=[self.propio.pk])

    def en_vivo(self):
        gestion.iniciar(self.releer())

    def test_el_capitan_ve_el_reloj_bajo_la_sede_solo_con_el_partido_en_vivo(self):
        self.assertNotContains(self.client.get(self.url), 'reloj-partido')
        self.en_vivo()
        html = self.client.get(self.url).content.decode()
        self.assertLess(html.index('class="partido-sede'), html.index('class="reloj-partido"'))
        self.assertLess(html.index('class="reloj-partido"'), html.index('class="partido-equipos"'))
        self.assertRegex(html, r'data-reloj-texto>00:0\d<')

    def test_no_hay_formulario_hasta_que_el_partido_esta_en_vivo(self):
        self.assertNotContains(self.client.get(self.url), 'Enviar un cambio')
        r = self.client.post(self.envio, {'sale': self.a1.id, 'entra': self.a3.id}, follow=True)
        self.assertContains(r, 'con el partido en vivo')
        self.assertFalse(CambioEnviado.objects.exists())

    def test_envia_un_cambio_y_la_mesa_lo_ve(self):
        self.en_vivo()
        r = self.client.get(self.url)
        self.assertContains(r, 'Enviar un cambio')
        self.assertContains(r, 'Enviar a la Mesa')
        r = self.client.post(self.envio, {'sale': self.a1.id, 'entra': self.a3.id}, follow=True)
        self.assertContains(r, 'Cambio enviado')
        self.assertContains(r, 'Mis cambios enviados')
        c = CambioEnviado.objects.get()
        self.assertEqual((c.equipo, c.sale, c.entra, c.estado, c.enviado_por), (self.a, self.a1, self.a3, 'pendiente', self.capi))
        # La Mesa lo ve en el buzón y en la barra
        self.client.force_login(self.mesa)
        self.assertContains(self.client.get(reverse('panel:cambios')), 'Ana 3')
        self.assertContains(self.client.get(reverse('panel:mesa')), 'class="insignia"')

    def test_las_opciones_son_los_de_la_cancha_y_los_de_la_banca(self):
        self.en_vivo()
        r = self.client.get(self.url)
        self.assertEqual({j.id for j in r.context['cancha']}, {self.a1.id, self.a2.id})
        self.assertEqual({j.id for j in r.context['banca']}, {self.a3.id})

    def test_tras_un_cambio_registrado_las_opciones_se_actualizan(self):
        self.en_vivo()
        c = CambioEnviado.objects.create(partido=self.releer(), equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.registrar_cambio(c, minuto=20)
        r = self.client.get(self.url)
        self.assertEqual({j.id for j in r.context['cancha']}, {self.a2.id, self.a3.id})
        self.assertEqual(r.context['banca'], [])  # quien salió no vuelve a entrar en fútbol

    def test_no_se_repiten_jugadores_con_un_cambio_pendiente(self):
        self.en_vivo()
        self.client.post(self.envio, {'sale': self.a1.id, 'entra': self.a3.id})
        r = self.client.post(self.envio, {'sale': self.a2.id, 'entra': self.a3.id}, follow=True)
        self.assertContains(r, 'Ya enviaste un cambio')
        self.assertEqual(CambioEnviado.objects.count(), 1)

    def test_rechaza_jugadores_sin_alineacion_o_ajenos(self):
        self.en_vivo()
        nuevo = Jugador.objects.create(equipo=self.a, nombre='Sin convocar', dorsal=9)
        for datos in ({'sale': self.a1.id, 'entra': nuevo.id}, {'sale': self.a1.id, 'entra': self.b1.id}, {'sale': self.a1.id}, {}):
            with self.subTest(datos):
                r = self.client.post(self.envio, datos, follow=True)
                self.assertContains(r, 'aviso-flotante error')
        self.assertFalse(CambioEnviado.objects.exists())

    def test_solo_el_capitan_de_ese_equipo(self):
        self.en_vivo()
        self.client.force_login(self.mesa)
        self.assertEqual(self.client.post(self.envio, {'sale': self.a1.id, 'entra': self.a3.id}).status_code, 403)
        otro = Usuario.objects.create_user('otro', password='x')
        Capitan.objects.create(usuario=otro, equipo=self.c)
        self.client.force_login(otro)
        self.assertEqual(self.client.post(self.envio, {'sale': self.a1.id, 'entra': self.a3.id}).status_code, 404)

    def test_la_mesa_registra_el_cambio_y_el_capitan_lo_ve_registrado(self):
        self.en_vivo()
        self.client.post(self.envio, {'sale': self.a1.id, 'entra': self.a3.id})
        c = CambioEnviado.objects.get()
        self.client.force_login(self.mesa)
        self.client.post(reverse('panel:accion', args=[self.propio.pk]), {'accion': 'cambio_registrar', 'cambio': c.id})
        self.client.force_login(self.capi)
        r = self.client.get(self.url)
        self.assertContains(r, 'Registrado')
        self.assertContains(r, '1&#x27;')  # y ya sale en las incidencias, con el minuto del reloj (el partido acaba de empezar)

    def test_en_voley_tambien(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        va, vb = crear_equipo(voley, 5, 'mixto'), crear_equipo(voley, 6, 'mixto')
        Capitan.objects.create(usuario=self.capi, equipo=va)
        j1, j2 = (Jugador.objects.create(equipo=va, nombre=f'V{n}', dorsal=n) for n in (1, 2))
        p = Partido.objects.create(fase_grupo=fase, equipo_a=va, equipo_b=vb, fecha_hora=timezone.now(), estado='en_vivo')
        Alineacion.objects.create(partido=p, jugador=j1, titular=True)
        Alineacion.objects.create(partido=p, jugador=j2, titular=False)
        r = self.client.post(reverse('panel:capitan_cambio', args=[p.pk]), {'sale': j1.id, 'entra': j2.id}, follow=True)
        self.assertContains(r, 'Cambio enviado')
