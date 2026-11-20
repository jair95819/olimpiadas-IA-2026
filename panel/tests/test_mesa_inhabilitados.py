"""Mesa de Control: jugadores inhabilitados por la Mesa y la tarjeta roja que inhabilita sola."""

import re

from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, Disciplina, Equipo, FaseGrupo, Jugador, Partido
from torneo.tests.base import crear_equipo

from ..estaticos import css_del_panel, js_del_panel
from .base import MesaBase


class InhabilitadosPorMesaTests(MesaBase):
    """«Por capitán» y «Por Mesa/Árbitro», y desde aquí la Mesa añade y retira inhabilitaciones."""

    def agregar(self, jugador, motivo='roja', **extra):
        return self.client.post(reverse('panel:inhabilitacion_agregar'), {'jugador': jugador.pk, 'motivo': motivo, **extra}, follow=True)

    def seccion(self, html, titulo, siguiente=None):
        ini = html.index(f'>{titulo}</h2>')
        return html[ini:html.index(f'>{siguiente}</h2>', ini)] if siguiente else html[ini:]

    def test_la_pantalla_tiene_las_dos_secciones_en_ese_orden(self):
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        self.assertLess(html.index('>Por capitán</h2>'), html.index('>Por Mesa/Árbitro</h2>'))
        self.assertIn('No hay jugadores inhabilitados por su capitán', html)
        self.assertIn('No hay jugadores inhabilitados por la Mesa', html)

    def test_cada_seccion_trae_solo_lo_suyo(self):
        Jugador.objects.filter(pk=self.a1.pk).update(habilitado=False)
        self.a2.inhabilitar_por_mesa('roja')
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        capitan = self.seccion(html, 'Por capitán', 'Por Mesa/Árbitro')
        mesa = self.seccion(html, 'Por Mesa/Árbitro')
        self.assertIn('Ana Uno', capitan)
        self.assertNotIn('Ana Dos', capitan)
        mesa_lista = mesa[mesa.index('plantel-mesa'):]  # sin el formulario, que lista a todos
        self.assertIn('Ana Dos', mesa_lista)
        self.assertIn('Tarjeta roja', mesa_lista)
        self.assertNotIn('Ana Uno', mesa_lista)

    def test_el_formulario_llega_cerrado_y_trae_su_x_para_cerrarlo(self):
        for hay_inhabilitados in (False, True):
            if hay_inhabilitados:
                self.a1.inhabilitar_por_mesa('roja')
            html = self.client.get(reverse('panel:inhabilitados')).content.decode()
            self.assertIn('<details class="plegable-nueva" id="nueva-inhabilitacion">', html)  # sin `open`, haya o no inhabilitados
            self.assertIn('<summary class="boton principal">+ Añadir inhabilitación</summary>', html)
            self.assertIn('class="cerrar-formulario" data-cerrar-details', html)

    def test_el_css_centra_los_botones_y_dibuja_la_x(self):
        css = css_del_panel()
        self.assertIn('.plegable-nueva > summary { display: flex; justify-content: center;', css)
        self.assertIn('.form-inhabilitar-boton { grid-column: 1 / -1; padding-bottom: 0.5rem; text-align: center; }', css)
        self.assertIn('.cerrar-formulario { position: absolute; top: 0.4rem; right: 0.5rem;', css)
        self.assertIn('[data-cerrar-details]', js_del_panel())

    def test_el_formulario_pide_pais_equipo_jugador_y_motivo(self):
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        form = re.search(r'<form method="post" action="[^"]*" class="form-inhabilitar" data-inhabilitar>.*?</form>', html, re.S).group(0)
        for etiqueta in ('País', 'Equipo', 'Jugador', 'Motivo'):
            self.assertIn(f'>{etiqueta}</label>', form)
        for motivo in ('Lesión', 'Tarjeta roja', 'Expulsión', 'Descalificación'):
            self.assertIn(f'>{motivo}</option>', form)
        self.assertIn('País 1', form)
        self.assertIn('Ana Uno', form)  # todos los jugadores, agrupados por equipo
        self.assertIn('<optgroup label="País 1 · Fútbol masculino"', form)

    def test_pais_y_equipo_ofrecen_todos_aunque_no_haya_jugadores(self):
        """Antes se armaban solo con los equipos que tenían jugadores: sin plantillas cargadas los desplegables quedaban vacíos."""
        Alineacion.objects.all().delete()
        Jugador.objects.all().delete()
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        form = re.search(r'<form method="post" action="[^"]*" class="form-inhabilitar".*?</form>', html, re.S).group(0)
        for pais in ('País 1', 'País 2', 'País 3'):
            self.assertIn(f'>{pais}</option>', form)  # el desplegable de país
            self.assertIn(f'<option value="{Equipo.objects.get(pais__nombre=pais).pk}"', form)  # y el de equipo
        self.assertIn('No hay jugadores registrados', form)  # el de jugador lo dice en vez de quedar mudo
        self.assertIn('>Lesión</option>', form)  # y el motivo siempre trae sus opciones

    def test_un_equipo_sin_jugadores_igual_aparece_en_el_desplegable_de_equipo(self):
        vacio = crear_equipo(self.futbol, 9)
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        self.assertIn(f'<option value="{vacio.pk}" data-pais="{vacio.pais_id}">País 9 · Fútbol masculino</option>', html)
        self.assertNotIn(f'data-equipo="{vacio.pk}"', html)  # pero sin grupo de jugadores

    def test_el_formulario_no_ofrece_a_quien_ya_esta_inhabilitado_por_la_mesa(self):
        self.a1.inhabilitar_por_mesa('lesion')
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        form = re.search(r'<form method="post" action="[^"]*" class="form-inhabilitar".*?</form>', html, re.S).group(0)
        self.assertNotIn('Ana Uno', form)
        self.assertIn('Ana Dos', form)

    def test_agregar_inhabilita_al_jugador_con_su_motivo(self):
        r = self.agregar(self.a1, 'expulsion')
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.inhabilitado_por_mesa)
        self.assertEqual(self.a1.motivo_inhabilitacion, 'expulsion')
        self.assertIsNotNone(self.a1.inhabilitado_desde)
        self.assertContains(r, 'Ana Uno')
        self.assertContains(r, 'quedó inhabilitado por la Mesa: expulsión')
        self.assertContains(r, 'Su capitán lo verá')

    def test_agregar_no_toca_lo_que_marco_su_capitan(self):
        Jugador.objects.filter(pk=self.a1.pk).update(habilitado=False)
        self.agregar(self.a1, 'roja')
        self.a1.refresh_from_db()
        self.assertFalse(self.a1.habilitado)  # lo del capitán sigue
        self.assertTrue(self.a1.inhabilitado_por_mesa)

    def test_agregar_pide_jugador_y_un_motivo_de_la_lista(self):
        r = self.client.post(reverse('panel:inhabilitacion_agregar'), {'motivo': 'roja'}, follow=True)
        self.assertContains(r, 'Elige el jugador')
        r = self.agregar(self.a1, 'porque-si')
        self.assertContains(r, 'Elige un motivo de la lista')
        self.a1.refresh_from_db()
        self.assertFalse(self.a1.inhabilitado_por_mesa)
        r = self.client.post(reverse('panel:inhabilitacion_agregar'), {'jugador': '99999', 'motivo': 'roja'}, follow=True)
        self.assertContains(r, 'Elige el jugador')

    def test_agregar_dos_veces_avisa(self):
        self.agregar(self.a1, 'roja')
        r = self.agregar(self.a1, 'lesion')
        self.assertContains(r, 'ya está inhabilitado por la Mesa')
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.motivo_inhabilitacion, 'roja')  # no se pisa

    def test_retirar_devuelve_al_jugador(self):
        self.a1.inhabilitar_por_mesa('roja')
        r = self.client.post(reverse('panel:inhabilitacion_retirar', args=[self.a1.pk]), follow=True)
        self.a1.refresh_from_db()
        self.assertFalse(self.a1.inhabilitado_por_mesa)
        self.assertEqual(self.a1.motivo_inhabilitacion, '')
        self.assertIsNone(self.a1.inhabilitado_desde)
        self.assertTrue(self.a1.disponible)
        self.assertContains(r, 'Se retiró la inhabilitación de Ana Uno')

    def test_retirar_a_quien_no_esta_inhabilitado_avisa(self):
        r = self.client.post(reverse('panel:inhabilitacion_retirar', args=[self.a1.pk]), follow=True)
        self.assertContains(r, 'no está inhabilitado por la Mesa')

    def test_la_lista_trae_el_boton_retirar_de_cada_uno(self):
        self.a1.inhabilitar_por_mesa('roja')
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        self.assertIn(f'action="{reverse("panel:inhabilitacion_retirar", args=[self.a1.pk])}"', html)
        self.assertIn('>Retirar</button>', html)

    def test_solo_la_mesa_puede(self):
        urls = (reverse('panel:inhabilitacion_agregar'), reverse('panel:inhabilitacion_retirar', args=[self.a1.pk]))
        self.client.force_login(self.capi)
        for url in urls:
            self.assertEqual(self.client.post(url, {'jugador': self.a1.pk, 'motivo': 'roja'}).status_code, 403)
        self.client.logout()
        for url in urls:
            self.assertEqual(self.client.post(url).status_code, 302)  # al login
        self.client.force_login(self.mesa)
        for url in urls:
            self.assertEqual(self.client.get(url).status_code, 405)  # solo POST
        self.a1.refresh_from_db()
        self.assertFalse(self.a1.inhabilitado_por_mesa)

    def test_el_administrador_tambien_puede(self):
        self.client.force_login(self.admin)
        self.agregar(self.a1, 'roja')
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.inhabilitado_por_mesa)

    def test_la_alineacion_de_la_mesa_marca_al_inhabilitado_por_la_mesa(self):
        self.a2.inhabilitar_por_mesa('roja')
        r = self.client.get(reverse('panel:alineacion', args=[self.propio.pk]))
        self.assertContains(r, 'Inhabilitado por la Mesa')

    def test_escanear_rechaza_a_un_inhabilitado_por_la_mesa(self):
        from django.core.exceptions import ValidationError

        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001')
        self.a1.refresh_from_db()
        self.a1.inhabilitar_por_mesa('roja')
        with self.assertRaises(ValidationError) as e:
            gestion.escanear(self.propio, '70000001', self.mesa)
        self.assertIn('inhabilitado por la mesa (tarjeta roja)', ' '.join(e.exception.messages))

    def test_el_css_y_el_js_del_formulario(self):
        css, js = css_del_panel(), js_del_panel()
        self.assertIn('.form-inhabilitar', css)
        self.assertIn('.etiqueta-motivo', css)
        self.assertIn('[data-inhabilitar]', js)


class TarjetaRojaInhabilitaTests(MesaBase):
    """Una tarjeta roja deja al jugador inhabilitado por la Mesa, solo; la Mesa lo retira a mano cuando cumple la sanción."""

    def setUp(self):
        super().setUp()
        self.hacer('iniciar')

    def roja(self, jugador, lado='A'):
        return self.hacer('incidencia', lado=lado, tipo='ROJA', jugador=jugador.id)

    def test_la_roja_inhabilita_al_jugador_por_la_mesa(self):
        r = self.roja(self.a1)
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.inhabilitado_por_mesa)
        self.assertEqual(self.a1.motivo_inhabilitacion, 'roja')
        self.assertIsNotNone(self.a1.inhabilitado_desde)
        self.assertFalse(self.a1.disponible)
        self.assertContains(r, 'Ana Uno (País 1) quedó inhabilitado por la Mesa (tarjeta roja)')
        self.assertContains(r, 'retira la sanción en Inhabilitados')  # el aviso dice qué sigue

    def test_aparece_en_por_mesa_arbitro_con_su_motivo(self):
        self.roja(self.a1)
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        lista = html[html.index('plantel-mesa'):]
        self.assertIn('Ana Uno', lista)
        self.assertIn('Tarjeta roja', lista)

    def test_la_amarilla_no_inhabilita(self):
        self.hacer('incidencia', lado='A', tipo='AMARILLA', jugador=self.a1.id)
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.disponible)

    def test_una_roja_sin_jugador_no_inhabilita_a_nadie(self):
        r = self.hacer('incidencia', lado='A', tipo='ROJA')
        self.assertNotContains(r, 'quedó inhabilitado')
        self.assertFalse(Jugador.objects.filter(inhabilitado_por_mesa=True).exists())

    def test_el_capitan_la_ve_como_inhabilitado_por_la_mesa(self):
        self.roja(self.a1)
        self.client.force_login(self.capi)
        r = self.client.get(reverse('panel:capitan_jugadores'))
        self.assertContains(r, 'Jugador inhabilitado por la Mesa')
        self.assertContains(r, 'Tarjeta roja')

    def test_ya_no_se_puede_convocar_a_una_alineacion_nueva(self):
        from django.core.exceptions import ValidationError

        self.roja(self.a1)
        otro = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.c, fecha_hora=timezone.now())
        self.a1.refresh_from_db()
        with self.assertRaises(ValidationError):
            Alineacion.objects.create(partido=otro, jugador=self.a1)

    def test_al_cumplir_la_sancion_la_mesa_la_retira_a_mano(self):
        self.roja(self.a1)
        self.client.post(reverse('panel:inhabilitacion_retirar', args=[self.a1.pk]))
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.disponible)

    def test_retirada_la_sancion_seguir_editando_el_partido_no_la_vuelve_a_poner(self):
        """Solo cuenta la tarjeta nueva: guardar otra incidencia del mismo partido no reaplica la roja de antes."""
        self.roja(self.a1)
        self.client.post(reverse('panel:inhabilitacion_retirar', args=[self.a1.pk]))
        self.hacer('incidencia', lado='B', tipo='AMARILLA', jugador=self.b1.id)
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.disponible)

    def test_una_segunda_roja_la_vuelve_a_aplicar(self):
        self.roja(self.a1)
        self.client.post(reverse('panel:inhabilitacion_retirar', args=[self.a1.pk]))
        self.roja(self.a1)
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.inhabilitado_por_mesa)

    def test_si_ya_estaba_inhabilitado_por_la_mesa_se_queda_como_estaba(self):
        self.a1.inhabilitar_por_mesa('lesion')
        r = self.roja(self.a1)
        self.a1.refresh_from_db()
        self.assertEqual(self.a1.motivo_inhabilitacion, 'lesion')  # no se pisa
        self.assertNotContains(r, 'quedó inhabilitado')

    def test_anular_la_roja_no_retira_nada_solo(self):
        """La Mesa decide: si la roja se anula, retira la inhabilitación a mano."""
        self.roja(self.a1)
        partido = self.releer()
        gestion.anular_incidencia(partido, gestion.token_de(partido.detalle['incidencias'][0], 0))
        self.a1.refresh_from_db()
        self.assertTrue(self.a1.inhabilitado_por_mesa)

    def test_tambien_por_la_edicion_completa_o_cualquier_otro_camino_que_guarde_el_partido(self):
        partido = self.releer()
        detalle = {**partido.detalle, 'incidencias': [*partido.detalle['incidencias'], {'tipo': 'ROJA', 'minuto': 3, 'equipo': 'B', 'jugador': self.b1.id}]}
        partido.detalle = detalle
        partido.save()
        self.b1.refresh_from_db()
        self.assertTrue(self.b1.inhabilitado_por_mesa)
        self.assertEqual([j.pk for j in partido.sanciones_aplicadas], [self.b1.pk])

    def test_en_voley_la_roja_es_una_penalizacion_y_no_inhabilita(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        va, vb = crear_equipo(voley, 11, 'mixto'), crear_equipo(voley, 12, 'mixto')
        ja = Jugador.objects.create(equipo=va, nombre='Vera', dorsal=1)
        partido = Partido.objects.create(fase_grupo=fase, equipo_a=va, equipo_b=vb, fecha_hora=timezone.now())
        Alineacion.objects.create(partido=partido, jugador=ja)
        d = partido.detalle
        d['incidencias'] = [{'equipo': 'A', 'tipo': 'ROJA', 'set': 1, 'puntos_a': 0, 'puntos_b': 0, 'jugador': ja.id}]
        partido.detalle = d
        partido.save()
        ja.refresh_from_db()
        self.assertTrue(ja.disponible)
