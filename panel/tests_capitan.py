"""Pantallas del capitán: su equipo, la alineación y los cambios de cada partido, habilitar/inhabilitar jugadores y la
competición. Un capitán solo toca lo de su equipo."""

import re

from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido, VerificacionAlineacion
from torneo.tests import crear_equipo

from . import roles
from .models import Capitan
from .tests import Datos, Usuario


class CapitanBase(Datos):
    """El capitán de `a` (país 1) con tres jugadores; su partido `propio` contra `b`, y el partido `ajeno` (b vs c)."""

    def setUp(self):
        self.client.force_login(self.capi)
        self.a1, self.a2, self.a3 = (Jugador.objects.create(equipo=self.a, nombre=f'Ana {n}', dorsal=n) for n in (1, 2, 3))
        self.b1, self.b2 = (Jugador.objects.create(equipo=self.b, nombre=f'Beto {n}', dorsal=n) for n in (1, 2))
        self.url = reverse('panel:capitan_partido', args=[self.propio.pk])

    def datos(self, **roles_):
        """Los campos del formulario de alineación de `a`: {'a1': 'titular', ...}; los demás, no convocados."""
        d = {f'a-j{j.id}': '' for j in (self.a1, self.a2, self.a3, self.jugador)}
        d.update({f'a-j{getattr(self, n).id}': rol for n, rol in roles_.items()})
        return d

    def convocados_de_a(self):
        return set(Alineacion.objects.filter(partido=self.propio, jugador__equipo=self.a).values_list('jugador_id', flat=True))

    def releer(self):
        return Partido.objects.get(pk=self.propio.pk)


class MiEquipoTests(CapitanBase):
    def test_muestra_el_proximo_partido_con_el_estado_de_la_alineacion(self):
        r = self.client.get(reverse('panel:capitan'))
        self.assertEqual(r.context['proximo'].pk, self.propio.pk)
        self.assertContains(r, 'Próximo partido')
        self.assertContains(r, 'Alineación sin registrar')
        self.assertContains(r, 'Registrar alineación')
        Alineacion.objects.create(partido=self.propio, jugador=self.a1)
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'Alineación registrada · falta que la Mesa valide a los jugadores')
        self.assertContains(r, 'Editar alineación')
        gestion.verificar(self.propio, self.a)
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'Alineación validada')
        self.assertContains(r, 'Ver alineación')

    def test_el_que_se_esta_jugando_es_el_proximo(self):
        otro = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.c, equipo_b=self.a, fecha_hora=timezone.now() + timezone.timedelta(days=1))
        Partido.objects.filter(pk=otro.pk).update(estado='en_vivo')
        r = self.client.get(reverse('panel:capitan'))
        self.assertEqual(r.context['proximo'].pk, otro.pk)
        self.assertContains(r, 'Ir al partido')
        self.assertEqual([p.pk for p in r.context['por_delante']], [self.propio.pk])

    def test_la_pantalla_principal_solo_trae_lo_que_urge(self):
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'Próximo partido')
        # Van en el menú, no en la pantalla principal: sus secciones no están (el menú sí las nombra).
        self.assertNotContains(r, '<h2 class="seccion-titulo">Jugadores</h2>')
        self.assertNotContains(r, '<h2 class="seccion-titulo">Resultados</h2>')
        self.assertNotContains(r, 'Ana 1')
        self.assertNotIn('plantel', r.context)
        self.assertNotIn('finalizados', r.context)

    def test_el_menu_lleva_a_jugadores_y_resultados(self):
        r = self.client.get(reverse('panel:capitan'))
        for nombre in ('panel:capitan', 'panel:capitan_jugadores', 'panel:capitan_resultados', 'panel:competicion'):
            self.assertContains(r, f'href="{reverse(nombre)}"')

    def test_partidos_por_delante(self):
        despues = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.c, equipo_b=self.a, fecha_hora=timezone.now() + timezone.timedelta(days=2))
        r = self.client.get(reverse('panel:capitan'))
        self.assertEqual([p.pk for p in r.context['por_delante']], [despues.pk])
        self.assertContains(r, 'Partidos por delante')

    def test_la_pagina_de_resultados_lista_lo_jugado_del_mas_reciente_al_mas_antiguo(self):
        viejo = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.c, fecha_hora=timezone.now() - timezone.timedelta(days=3),
            estado='finalizado', detalle={'goles_a': 2, 'goles_b': 0, 'incidencias': []},
        )
        nuevo = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.c, equipo_b=self.a, fecha_hora=timezone.now() - timezone.timedelta(days=1),
            estado='finalizado', detalle={'goles_a': 0, 'goles_b': 1, 'incidencias': []},
        )
        r = self.client.get(reverse('panel:capitan_resultados'))
        self.assertEqual([p.pk for p in r.context['finalizados']], [nuevo.pk, viejo.pk])
        self.assertContains(r, 'Resultados')
        self.assertNotContains(r, 'Próximo partido')
        self.assertContains(self.client.get(reverse('panel:capitan_resultados')), reverse('panel:capitan_partido', args=[nuevo.pk]))

    def test_resultados_sin_partidos_jugados(self):
        self.assertContains(self.client.get(reverse('panel:capitan_resultados')), 'todavía no jugó ningún partido')

    def test_la_lista_de_jugadores_trae_sus_numeros(self):
        r = self.client.get(reverse('panel:capitan_jugadores'))
        for j in (self.a1, self.a2, self.a3, self.jugador):
            self.assertContains(r, j.nombre)
        self.assertNotContains(r, 'Beto 1')  # el rival
        self.assertContains(r, 'Inhabilitar')
        self.assertContains(r, 'PJ')

    def test_el_equipo_elegido_se_recuerda_al_pasar_de_una_pagina_a_otra(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        otro = crear_equipo(voley, 1, 'mixto')
        Capitan.objects.create(usuario=self.capi, equipo=otro)
        self.assertEqual(self.client.get(reverse('panel:capitan_jugadores'), {'equipo': otro.id}).context['equipo'], otro)
        for nombre in ('panel:capitan', 'panel:capitan_jugadores', 'panel:capitan_resultados'):  # el menú no lleva `?equipo=`
            self.assertEqual(self.client.get(reverse(nombre)).context['equipo'], otro, nombre)
        self.assertEqual(self.client.get(reverse('panel:capitan'), {'equipo': self.a.id}).context['equipo'], self.a)

    def test_las_paginas_nuevas_solo_son_del_capitan(self):
        self.client.force_login(self.mesa)
        for nombre in ('panel:capitan_jugadores', 'panel:capitan_resultados'):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse('panel:capitan_jugadores')).status_code, 302)

    def test_sin_equipo_las_paginas_avisan(self):
        sin = Usuario.objects.create_user('suelto', password='x')
        sin.groups.add(Group.objects.get(name=roles.GRUPO_CAPITANES))
        self.client.force_login(sin)
        for nombre in ('panel:capitan', 'panel:capitan_jugadores', 'panel:capitan_resultados'):
            self.assertContains(self.client.get(reverse(nombre)), 'Todavía no tienes un equipo asignado')

    def test_varios_equipos_se_eligen_con_pestanas(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        otro = crear_equipo(voley, 1, 'mixto')
        Capitan.objects.create(usuario=self.capi, equipo=otro)
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'Mis equipos')
        r = self.client.get(reverse('panel:capitan'), {'equipo': otro.id})
        self.assertEqual(r.context['equipo'], otro)
        self.assertContains(r, 'No tienes partidos por jugar')

    def varios_deportes(self):
        """El capitán de `a` (fútbol) capitanea también un equipo de vóley, que tiene su propio partido para mañana."""
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Grupo V', tipo='grupo')
        otro, rival = crear_equipo(voley, 1, 'mixto'), crear_equipo(voley, 2, 'mixto')
        Capitan.objects.create(usuario=self.capi, equipo=otro)
        partido = Partido.objects.create(fase_grupo=fase, equipo_a=otro, equipo_b=rival, fecha_hora=timezone.now() + timezone.timedelta(days=1))
        return otro, partido

    def test_con_varios_equipos_hay_una_pestana_todos_los_deportes(self):
        self.varios_deportes()
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'href="?equipo=todos"')
        self.assertContains(r, 'Todos los deportes')
        self.assertFalse(r.context['todos'])  # no es la de salida: sigue viéndose el equipo de siempre
        self.assertEqual(r.context['equipo'], self.a)

    def test_con_un_solo_equipo_no_hay_pestana_ni_vista_de_todos(self):
        r = self.client.get(reverse('panel:capitan'), {'equipo': 'todos'})
        self.assertNotContains(r, 'Todos los deportes')
        self.assertFalse(r.context['todos'])
        self.assertEqual(r.context['proximo'].pk, self.propio.pk)

    def test_todos_los_deportes_junta_los_partidos_de_todos_sus_equipos(self):
        otro, voley = self.varios_deportes()
        r = self.client.get(reverse('panel:capitan'), {'equipo': 'todos'})
        self.assertTrue(r.context['todos'])
        self.assertEqual(r.context['proximo'].pk, self.propio.pk)  # el más cercano de todos
        self.assertEqual([p.pk for p in r.context['por_delante']], [voley.pk])
        self.assertContains(r, 'Vóley mixto')  # la etiqueta del deporte, porque ahora se mezclan
        self.assertContains(r, 'Fútbol masculino')
        self.assertContains(r, 'Todos los deportes</p>')  # la cabecera
        self.assertContains(r, 'aria-current="page">Todos los deportes</a>')
        # La alineación de cada partido es la de su equipo.
        Alineacion.objects.create(partido=voley, jugador=Jugador.objects.create(equipo=otro, nombre='Vera', dorsal=1))
        por_delante = self.client.get(reverse('panel:capitan'), {'equipo': 'todos'}).context['por_delante'][0]
        self.assertEqual(por_delante.alineacion_estado, 'registrada')
        self.assertEqual(r.context['proximo'].alineacion_estado, 'sin_registrar')

    def test_todos_los_deportes_no_trae_partidos_de_otros(self):
        self.varios_deportes()
        r = self.client.get(reverse('panel:capitan'), {'equipo': 'todos'})
        ids = {r.context['proximo'].pk, *(p.pk for p in r.context['por_delante'])}
        self.assertNotIn(self.ajeno.pk, ids)  # b vs c no es de ninguno de sus equipos

    def test_lo_que_juega_un_equipo_en_vivo_sale_primero_entre_todos(self):
        _, voley = self.varios_deportes()
        Partido.objects.filter(pk=voley.pk).update(estado='en_vivo')
        r = self.client.get(reverse('panel:capitan'), {'equipo': 'todos'})
        self.assertEqual(r.context['proximo'].pk, voley.pk)
        self.assertEqual([p.pk for p in r.context['por_delante']], [self.propio.pk])

    def test_todos_los_deportes_se_recuerda_hasta_elegir_un_equipo(self):
        otro, _ = self.varios_deportes()
        self.client.get(reverse('panel:capitan'), {'equipo': 'todos'})
        self.assertTrue(self.client.get(reverse('panel:capitan')).context['todos'])  # el menú no lleva `?equipo=`
        self.assertEqual(self.client.get(reverse('panel:capitan_jugadores')).context['equipo'], self.a)  # las demás páginas siguen por equipo
        r = self.client.get(reverse('panel:capitan'), {'equipo': otro.id})
        self.assertFalse(r.context['todos'])
        self.assertEqual(r.context['equipo'], otro)
        self.assertFalse(self.client.get(reverse('panel:capitan')).context['todos'])

    def test_los_equipos_van_en_lista_en_escritorio_y_en_desplegable_en_el_celular(self):
        otro, _ = self.varios_deportes()
        html = self.client.get(reverse('panel:capitan')).content.decode()
        lista = re.search(r'<nav class="pestanas solo-escritorio" aria-label="Mis equipos">.*?</nav>', html, re.S).group(0)
        menu = re.search(r'<details class="filtro-desplegable centrado solo-celular".*?</details>', html, re.S).group(0)
        for opciones in (lista, menu.split('<nav', 1)[1]):  # las mismas opciones, en el mismo orden (del desplegable, sin su resumen)
            self.assertLess(opciones.index('Todos los deportes'), opciones.index('País 1 · Fútbol masculino'))
            self.assertIn('País 1 · Vóley mixto', opciones)
            self.assertIn(f'href="?equipo={otro.id}"', opciones)
            self.assertEqual(opciones.count('aria-current="page"'), 1)  # la opción actual
        self.assertIn('<summary class="filtro-pastilla">País 1 · Fútbol masculino</summary>', menu)  # lo que se está viendo
        self.assertIn('id="elegir-equipo"', menu)  # sigue abierto cuando la página se actualiza sola
        r = self.client.get(reverse('panel:capitan'), {'equipo': 'todos'})
        self.assertIn('<summary class="filtro-pastilla">Todos los deportes</summary>', r.content.decode())

    def test_el_css_muestra_la_lista_solo_en_escritorio_y_el_desplegable_solo_en_el_celular(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parent / 'static/panel/panel.css').read_text()
        self.assertIn('.solo-celular { display: none; }', css)  # escritorio: sin desplegable
        self.assertIn('.solo-escritorio { display: none; }', css)  # celular: sin lista
        self.assertNotIn('.lamina-cabecera .filtro-desplegable.centrado { display: block', css)  # no le gana a `.solo-celular`

    def test_la_lista_y_el_desplegable_estan_en_todas_las_paginas_del_equipo(self):
        otro, _ = self.varios_deportes()
        for nombre in ('panel:capitan', 'panel:capitan_jugadores', 'panel:capitan_resultados'):
            r = self.client.get(reverse(nombre), {'equipo': otro.id})
            self.assertContains(r, '<summary class="filtro-pastilla">País 1 · Vóley mixto</summary>', msg_prefix=nombre)
            self.assertContains(r, 'class="pestanas solo-escritorio"', msg_prefix=nombre)

    def test_con_un_solo_equipo_no_hay_desplegable(self):
        self.assertNotContains(self.client.get(reverse('panel:capitan')), 'filtro-desplegable')

    def test_la_pestana_solo_esta_en_mi_equipo(self):
        self.varios_deportes()
        for nombre in ('panel:capitan_jugadores', 'panel:capitan_resultados'):
            self.assertNotContains(self.client.get(reverse(nombre)), 'Todos los deportes')

    def test_no_se_puede_mirar_el_equipo_de_otro(self):
        r = self.client.get(reverse('panel:capitan'), {'equipo': self.c.id})  # un equipo que no es suyo: cae en el suyo
        self.assertEqual(r.context['equipo'], self.a)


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
        self.assertContains(r, 'ya está validada')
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
        self.assertContains(r, 'terminó')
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


class CompeticionTests(CapitanBase):
    def test_las_categorias_van_en_lista_en_escritorio_y_en_desplegable_en_el_celular(self):
        r = self.client.get(reverse('panel:competicion'))
        html = r.content.decode()
        lista = re.search(r'<nav class="pestanas solo-escritorio" aria-label="Categorías">.*?</nav>', html, re.S).group(0)
        menu = re.search(r'<details class="filtro-desplegable centrado solo-celular">.*?</details>', html, re.S).group(0)
        self.assertIn(f'<summary class="filtro-pastilla">{r.context["elegida"]["nombre"]}</summary>', menu)
        self.assertEqual(menu.count('class="filtro-opcion"'), len(r.context['categorias']))
        self.assertEqual(lista.count('<a '), len(r.context['categorias']))
        for opciones in (lista, menu):
            self.assertEqual(opciones.count('aria-current="page"'), 1)
        self.assertIn('aria-label="Vista"', html)  # las vistas (Partidos, Fase de Grupos, Eliminatoria) siguen siendo pestañas

    def setUp(self):
        super().setUp()
        self.final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        Partido.objects.create(fase_grupo=self.final, fecha_hora=timezone.now() + timezone.timedelta(days=3), sede='Cancha principal')
        Partido.objects.filter(pk=self.propio.pk).update(
            estado='finalizado', detalle={'goles_a': 2, 'goles_b': 1, 'incidencias': []}, ganador=self.a,
        )

    def test_se_abre_la_categoria_del_capitan_en_partidos(self):
        r = self.client.get(reverse('panel:competicion'))
        self.assertEqual(r.context['vista'], 'partidos')
        self.assertEqual(r.context['elegida']['nombre'], 'Fútbol masculino')
        self.assertContains(r, 'Grupo A')
        self.assertContains(r, 'País 1')
        self.assertContains(r, 'País 3')  # ve toda la competición, no solo lo suyo

    def test_tablas_con_su_equipo_resaltado(self):
        r = self.client.get(reverse('panel:competicion'), {'vista': 'tablas'})
        (tabla,) = r.context['tablas']
        self.assertEqual(tabla['fase'].nombre, 'Grupo A')
        primero = tabla['filas'][0]
        self.assertEqual((primero['fila']['equipo'], primero['fila']['posicion'], primero['celdas'][0]['valor']), (self.a, 1, 3))  # ganó: 3 puntos
        self.assertTrue(primero['mia'])
        self.assertFalse(tabla['filas'][-1]['mia'])
        self.assertContains(r, 'class="propia')
        self.assertContains(r, 'DF')

    def test_las_vistas_van_en_una_fila_que_se_desliza(self):
        r = self.client.get(reverse('panel:competicion'))
        fila = re.search(r'<div class="desliza vistas" data-desliza>.*?</div>', r.content.decode(), re.S).group(0)
        self.assertIn('<nav class="pestanas" aria-label="Vista">', fila)
        for nombre in ('Partidos', 'Fase de Grupos', 'Eliminatoria'):
            self.assertIn(f'>{nombre}</a>', fila)
        self.assertEqual(fila.count('aria-current="page"'), 1)
        self.assertIn('data-desliza-paso="-1"', fila)  # y sus flechas
        self.assertIn('data-desliza-paso="1"', fila)

    def test_la_tabla_trae_la_abreviatura_del_pais_si_la_tiene(self):
        self.a.pais.abreviatura = 'abc'
        self.a.pais.save()
        html = self.client.get(reverse('panel:competicion'), {'vista': 'tablas'}).content.decode()
        propia = re.search(r'<div class="celda-equipo con-abrev">.*?</div>', html, re.S).group(0)
        self.assertIn('<abbr class="abrev" title="País 1">ABC</abbr>', propia)  # en mayúsculas, con el nombre completo al pasar el cursor
        self.assertIn('<span class="nombre-pais">País 1</span>', propia)
        # Los países sin abreviatura siguen como antes: solo el nombre.
        self.assertEqual(html.count('class="celda-equipo con-abrev"'), 1)
        self.assertEqual(html.count('<abbr class="abrev"'), 1)

    def test_el_css_muestra_bandera_y_abreviatura_en_el_celular(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parent / 'static/panel/panel.css').read_text()
        self.assertIn('.celda-equipo.con-abrev .nombre-pais { display: none; }', css)
        self.assertIn('.celda-equipo.con-abrev img { display: block;', css)

    def test_la_tabla_marca_a_quienes_clasifican(self):
        """Franja verde en el celular: en fútbol, los dos primeros de cada grupo (hay eliminatoria: la Final del setUp)."""
        (tabla,) = self.client.get(reverse('panel:competicion'), {'vista': 'tablas'}).context['tablas']
        self.assertEqual([f['clasifica'] for f in tabla['filas']], [True, True, False])
        html = self.client.get(reverse('panel:competicion'), {'vista': 'tablas'}).content.decode()
        self.assertEqual(html.count('clasifica"'), 2)

    def test_sin_eliminatoria_nadie_clasifica(self):
        Partido.objects.filter(fase_grupo=self.final).delete()
        self.final.delete()
        (tabla,) = self.client.get(reverse('panel:competicion'), {'vista': 'tablas'}).context['tablas']
        self.assertEqual([f['clasifica'] for f in tabla['filas']], [False, False, False])

    def test_el_css_de_los_grupos_en_el_celular_lleva_franja_abreviatura_y_puntos_al_final(self):
        from pathlib import Path

        css = (Path(__file__).resolve().parent / 'static/panel/panel.css').read_text()
        for pieza in ('.tabla-grupo .tabla-posiciones tr.clasifica td:first-child { border-left-color: var(--forma-g); }',
                      'grid-template-columns: 2.6rem minmax(0, 1fr) repeat(6, 1.9rem)',
                      '.tabla-grupo .tabla-posiciones th.pts, .tabla-grupo .tabla-posiciones td.pts { order: 9; }'):
            self.assertIn(pieza, css)
        self.assertNotIn('background: var(--superficie); color: var(--tinta); }\n  .lamina-cuerpo .grupo.tabla-grupo h2', css)  # el panel sigue verde, no una tarjeta clara

    def semifinales(self, con_tercero=False):
        """Dos semifinales (la primera con `a` contra `c`, la segunda sin equipos) que alimentan a la Final del setUp."""
        semi = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Semifinal', tipo='eliminatoria')
        hora = timezone.now() + timezone.timedelta(days=1)
        s1 = Partido.objects.create(fase_grupo=semi, equipo_a=self.a, equipo_b=self.c, fecha_hora=hora)
        s2 = Partido.objects.create(fase_grupo=semi, fecha_hora=hora + timezone.timedelta(hours=1))
        if con_tercero:
            tercer = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Tercer puesto', tipo='eliminatoria')
            Partido.objects.create(fase_grupo=tercer, fecha_hora=hora + timezone.timedelta(days=2))
        return s1, s2

    def llave(self, **kw):
        return self.client.get(reverse('panel:competicion'), {'vista': 'eliminatoria'})

    def test_las_llaves_del_celular_van_por_fase_con_botones(self):
        self.semifinales()
        r = self.llave()
        llave = r.context['llave']
        self.assertEqual([f['nombre'] for f in llave['fases']], ['Semifinal', 'Final'])
        self.assertEqual(llave['activa'], 'semifinal')  # la primera con algo por jugar
        semis = llave['fases'][0]['bloques'][0]['cruces']
        self.assertEqual([c['etiqueta'] for c in semis], ['Semifinal 1', 'Semifinal 2'])
        html = r.content.decode()
        self.assertIn('<div class="llave-movil" data-llave>', html)
        self.assertIn('data-llave-fase="semifinal" aria-current="true"', html)
        self.assertIn('data-llave-fase="final"', html)
        # Solo la fase activa se ve: la otra llega oculta y los botones la muestran.
        self.assertIn('data-llave-panel="semifinal" aria-label="Semifinal">', html)
        self.assertIn('data-llave-panel="final" aria-label="Final" hidden>', html)
        self.assertNotIn('llave-tablero', html)  # ya no hay tablero con líneas
        self.assertIn('class="fases-eliminatoria con-llave"', html)  # la lista de siempre queda para el escritorio

    def test_la_final_va_en_dorado_y_el_tercer_puesto_debajo(self):
        self.semifinales(con_tercero=True)
        r = self.llave()
        final = r.context['llave']['fases'][1]
        self.assertEqual([(b['titulo'], b['final']) for b in final['bloques']], [('Final', True), ('Tercer puesto', False)])
        html = r.content.decode()
        panel = re.search(r'<section class="llave-fase" data-llave-panel="final".*?</section>', html, re.S).group(0)
        self.assertLess(panel.index('>Final</h3>'), panel.index('>Tercer puesto</h3>'))
        self.assertEqual(panel.count('llave-cruce es-final'), 1)  # solo la final es dorada
        self.assertIn('llave-titulo es-final', panel)

    def test_la_fase_activa_es_la_primera_con_algo_por_jugar(self):
        s1, s2 = self.semifinales()
        for s_ in (s1, s2):
            Partido.objects.filter(pk=s_.pk).update(estado='finalizado', detalle={'goles_a': 1, 'goles_b': 0, 'incidencias': []}, ganador=s_.equipo_a or self.a)
        # Con las semifinales terminadas se abre la Final.
        self.assertEqual(self.llave().context['llave']['activa'], 'final')
        Partido.objects.filter(fase_grupo=self.final).update(estado='finalizado')
        self.assertEqual(self.llave().context['llave']['activa'], 'final')  # y si todo terminó, la última

    def test_la_final_espera_a_los_ganadores_y_los_cruces_sin_equipos_dicen_por_definir(self):
        self.semifinales()
        llave = self.llave().context['llave']
        final = llave['fases'][1]['bloques'][0]['cruces'][0]
        self.assertEqual([l['espera'] for l in final['lados']], ['Ganador semifinal 1', 'Ganador semifinal 2'])
        self.assertEqual([l['espera'] for l in llave['fases'][0]['bloques'][0]['cruces'][1]['lados']], ['Por definir', 'Por definir'])
        self.assertContains(self.llave(), 'Ganador semifinal 2')

    def test_la_semifinal_terminada_pone_a_su_ganador_en_la_final(self):
        s1, _ = self.semifinales()
        Partido.objects.filter(pk=s1.pk).update(estado='finalizado', detalle={'goles_a': 2, 'goles_b': 0, 'incidencias': []}, ganador=self.a)
        llave = self.llave().context['llave']
        semi1 = llave['fases'][0]['bloques'][0]['cruces'][0]
        final = llave['fases'][1]['bloques'][0]['cruces'][0]
        self.assertEqual([l['gana'] for l in semi1['lados']], [True, False])
        self.assertEqual([l['tanteo'] for l in semi1['lados']], [2, 0])
        self.assertTrue(semi1['lados'][1]['perdio'])
        self.assertEqual(final['lados'][0]['equipo'], self.a)  # ya sabe a uno de sus finalistas
        self.assertIsNone(final['lados'][1]['equipo'])  # y espera al otro
        self.assertEqual(final['lados'][1]['espera'], 'Ganador semifinal 2')

    def test_la_final_terminada_muestra_al_campeon(self):
        self.semifinales()
        Partido.objects.filter(fase_grupo=self.final).update(estado='finalizado', detalle={'goles_a': 1, 'goles_b': 0, 'incidencias': []})
        final = Partido.objects.get(fase_grupo=self.final)
        Partido.objects.filter(pk=final.pk).update(equipo_a=self.a, equipo_b=self.c, ganador=self.a)
        r = self.llave()
        self.assertEqual(r.context['llave']['fases'][1]['bloques'][0]['cruces'][0]['campeon'], self.a)
        self.assertContains(r, 'Campeón · País 1')

    def test_en_las_llaves_se_resalta_el_equipo_del_capitan(self):
        self.semifinales()
        semi1 = self.llave().context['llave']['fases'][0]['bloques'][0]['cruces'][0]
        self.assertEqual([l['mia'] for l in semi1['lados']], [True, False])
        self.assertContains(self.llave(), 'llave-eq mia')

    def test_las_llaves_muestran_bandera_o_abreviatura_y_el_tanteo(self):
        self.semifinales()
        self.a.pais.abreviatura = 'abc'
        self.a.pais.bandera_url = 'https://ejemplo.test/a.png'
        self.a.pais.save()
        html = self.llave().content.decode()
        self.assertIn('<img src="https://ejemplo.test/a.png" alt="">', html)
        self.assertIn('<abbr class="codigo" title="País 1">ABC</abbr>', html)
        self.assertIn('<abbr class="codigo" title="País 3">País 3</abbr>', html)  # sin abreviatura: el nombre

    def test_una_sola_final_es_una_sola_fase(self):
        """El fútbol femenino es un solo partido: la final sola, sin semifinales."""
        llave = self.llave().context['llave']  # solo la Final del setUp
        self.assertEqual([f['nombre'] for f in llave['fases']], ['Final'])
        self.assertEqual(llave['activa'], 'final')

    def test_sin_eliminatoria_no_hay_llaves_ni_se_calculan_en_otras_vistas(self):
        Partido.objects.filter(fase_grupo=self.final).delete()
        self.final.delete()
        self.assertIsNone(self.client.get(reverse('panel:competicion'), {'vista': 'eliminatoria'}).context['llave'])
        self.assertNotContains(self.client.get(reverse('panel:competicion'), {'vista': 'eliminatoria'}), 'llave-movil')
        self.semifinales()
        self.assertNotIn('llave', self.client.get(reverse('panel:competicion')).context)  # Partidos
        self.assertNotIn('llave', self.client.get(reverse('panel:competicion'), {'vista': 'tablas'}).context)

    def test_el_css_y_el_js_de_las_llaves_existen(self):
        from pathlib import Path

        base = Path(__file__).resolve().parent / 'static/panel'
        css, js = (base / 'panel.css').read_text(), (base / 'panel.js').read_text()
        for pieza in ('@media (max-width: 760px)', '.llave-cruce.es-final', '.llave-eq.gana .tanteo', '.llave-fase[hidden]'):
            self.assertIn(pieza, css)
        self.assertIn('data-llave-fase', js)

    def con_incidencias(self):
        """El partido `propio` con dos goles de Ana 1 (uno asistido por Ana 2), uno de Beto 1 y una amarilla para Beto 1."""
        Partido.objects.filter(pk=self.propio.pk).update(estado='finalizado', detalle={'goles_a': 2, 'goles_b': 1, 'incidencias': [
            {'tipo': 'GOL', 'minuto': 5, 'equipo': 'A', 'jugador': self.a1.id, 'asistencia': self.a2.id},
            {'tipo': 'GOL', 'minuto': 9, 'equipo': 'A', 'jugador': self.a1.id},
            {'tipo': 'GOL', 'minuto': 12, 'equipo': 'B', 'jugador': self.b1.id},
            {'tipo': 'AMARILLA', 'minuto': 14, 'equipo': 'B', 'jugador': self.b1.id},
        ]})

    def test_estadisticas_es_una_vista_mas_con_una_pestana_por_tabla(self):
        self.con_incidencias()
        r = self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas'})
        html = r.content.decode()
        self.assertEqual([v for v, _ in r.context['vistas']], ['partidos', 'tablas', 'eliminatoria', 'estadisticas'])
        self.assertIn('>Estadísticas</a>', html)
        fila = re.search(r'<nav class="pestanas" aria-label="Tabla de estadísticas">.*?</nav>', html, re.S).group(0)
        for titulo in ('Goles', 'Asistencias', 'Tarjetas Amarillas', 'Tarjetas Rojas'):  # fútbol: las cuatro
            self.assertIn(f'>{titulo}</a>', fila)
        self.assertEqual(fila.count('aria-current="page"'), 1)
        self.assertIn('class="desliza vistas" data-desliza', html)  # una sola fila, deslizable

    def test_goles_ordena_por_total_y_comparte_posicion_en_empates(self):
        self.con_incidencias()
        r = self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas'})
        self.assertEqual(r.context['estadistica']['clave'], 'goles')  # la de salida
        filas = r.context['estadistica_filas']
        self.assertEqual([(f['fila']['jugador'], f['fila']['total'], f['fila']['posicion']) for f in filas], [(self.a1, 2, 1), (self.b1, 1, 2)])
        self.assertContains(r, 'Ana 1')
        self.assertContains(r, '<td class="pts">2</td>')

    def test_cada_pestana_cuenta_lo_suyo(self):
        self.con_incidencias()
        por = lambda tabla: self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas', 'tabla': tabla}).context  # noqa: E731
        self.assertEqual([f['fila']['jugador'] for f in por('asistencias')['estadistica_filas']], [self.a2])
        self.assertEqual([f['fila']['jugador'] for f in por('amarillas')['estadistica_filas']], [self.b1])
        r = self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas', 'tabla': 'rojas'})
        self.assertEqual(r.context['estadistica_filas'], [])
        self.assertContains(r, 'Aún no hay tarjetas rojas.')
        self.assertEqual(por('inventada')['estadistica']['clave'], 'goles')  # una tabla que no existe cae en la primera

    def test_se_resaltan_los_jugadores_de_su_equipo(self):
        self.con_incidencias()
        r = self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas'})
        self.assertEqual([f['mia'] for f in r.context['estadistica_filas']], [True, False])  # Ana 1 es de su equipo; Beto 1, no
        self.assertContains(r, '<tr class="propia">')

    def test_sin_incidencias_dice_que_no_hay(self):
        r = self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas'})
        self.assertContains(r, 'Aún no hay goles registrados.')

    def test_el_voley_solo_tiene_las_tarjetas(self):
        from .competicion import tablas_de_estadistica

        self.assertEqual([t['clave'] for t in tablas_de_estadistica('voley')], ['amarillas', 'rojas'])
        self.assertEqual([t['clave'] for t in tablas_de_estadistica('futbol')], ['goles', 'asistencias', 'amarillas', 'rojas'])

    def test_las_categorias_conservan_la_vista_de_estadisticas(self):
        r = self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas'})
        self.assertContains(r, 'vista=estadisticas"')  # los enlaces de categoría siguen en Estadísticas

    def test_el_pais_en_la_tabla_trae_la_abreviatura(self):
        self.con_incidencias()
        self.a.pais.abreviatura = 'abc'
        self.a.pais.save()
        self.assertContains(self.client.get(reverse('panel:competicion'), {'vista': 'estadisticas'}), '<abbr class="abrev" title="País 1">ABC</abbr>')

    def test_las_columnas_secundarias_se_marcan_para_ocultarlas_en_el_celular(self):
        r = self.client.get(reverse('panel:competicion'), {'vista': 'tablas'})
        (tabla,) = r.context['tablas']
        self.assertEqual([c['titulo'] for c in tabla['columnas'] if c['opc']], ['GF', 'GC'])  # fútbol
        self.assertEqual([c['titulo'] for c in tabla['columnas'] if c['pts']], ['PTS'])
        self.assertContains(r, '<th class=" opc">GF</th>')
        self.assertContains(r, '<th class="pts">PTS</th>')
        self.assertContains(r, '<td class="pts">3</td>')

    def test_eliminatoria_lista_solo_las_fases_de_eliminatoria(self):
        r = self.client.get(reverse('panel:competicion'), {'vista': 'eliminatoria'})
        self.assertEqual([s['fase'].nombre for s in r.context['secciones']], ['Final'])
        self.assertContains(r, 'Por definir')
        self.assertNotContains(r, 'Grupo A')

    def test_sin_fase_de_grupos_no_hay_tablas(self):
        femenino = FaseGrupo.objects.create(disciplina=self.futbol, genero='femenino', nombre='Final', tipo='eliminatoria')
        r = self.client.get(reverse('panel:competicion'), {'disciplina': self.futbol.id, 'genero': 'femenino', 'vista': 'tablas'})
        self.assertContains(r, 'no tiene fase de grupos')
        self.assertEqual(r.context['tablas'], [])
        self.assertIsNotNone(femenino)

    def test_vista_desconocida_cae_en_partidos(self):
        self.assertEqual(self.client.get(reverse('panel:competicion'), {'vista': 'robo'}).context['vista'], 'partidos')

    def test_enlace_al_cartel_de_llaves_del_livescore(self):
        with self.settings(LIVESCORE_URL='http://livescore.example'):
            r = self.client.get(reverse('panel:competicion'), {'vista': 'eliminatoria'})
        self.assertContains(r, f'http://livescore.example/eliminatoria/{self.futbol.id}/masculino')
        self.assertNotContains(self.client.get(reverse('panel:competicion'), {'vista': 'eliminatoria'}), 'cartel de llaves')

    def test_solo_para_capitanes(self):
        self.client.force_login(self.mesa)
        self.assertEqual(self.client.get(reverse('panel:competicion')).status_code, 403)

    def test_el_capitan_ve_el_detalle_de_un_partido_rival(self):
        r = self.client.get(reverse('panel:competicion_partido', args=[self.ajeno.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, 'Ir a mi alineación')  # no es su partido: no hay botón a su alineación
        self.assertNotContains(r, reverse('panel:capitan_partido', args=[self.ajeno.pk]))
        self.assertContains(r, 'País 2')
        self.assertContains(r, 'País 3')

    def test_el_detalle_de_su_partido_lleva_a_su_alineacion(self):
        r = self.client.get(reverse('panel:competicion_partido', args=[self.propio.pk]))
        self.assertContains(r, reverse('panel:capitan_partido', args=[self.propio.pk]))

    def test_la_lista_de_partidos_enlaza_a_todos_los_detalles(self):
        r = self.client.get(reverse('panel:competicion'))
        self.assertContains(r, reverse('panel:competicion_partido', args=[self.ajeno.pk]))
        self.assertContains(r, reverse('panel:competicion_partido', args=[self.propio.pk]))

    def test_la_final_se_marca_en_la_lista_y_en_su_detalle(self):
        r = self.client.get(reverse('panel:competicion'))
        self.assertContains(r, 'es-final')
        self.assertContains(r, 'distintivo-final')
        final = self.final.partidos.first()
        r = self.client.get(reverse('panel:competicion_partido', args=[final.pk]))
        self.assertContains(r, 'panel-final')

    def test_el_orden_de_las_fases_grupos_semifinal_tercero_final(self):
        semi = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Semifinal', tipo='eliminatoria')
        tercero = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Tercer puesto', tipo='eliminatoria')
        for fase in (tercero, semi):
            Partido.objects.create(fase_grupo=fase, fecha_hora=timezone.now() + timezone.timedelta(days=2))
        r = self.client.get(reverse('panel:competicion'))
        self.assertEqual([s['fase'].nombre for s in r.context['secciones']], ['Grupo A', 'Semifinal', 'Tercer puesto', 'Final'])
        self.assertContains(r, 'fases-eliminatoria')

    def test_el_detalle_de_rival_solo_para_capitanes(self):
        self.client.force_login(self.mesa)
        self.assertEqual(self.client.get(reverse('panel:competicion_partido', args=[self.ajeno.pk])).status_code, 403)

    def test_partido_inexistente_es_404(self):
        self.assertEqual(self.client.get(reverse('panel:competicion_partido', args=[999999])).status_code, 404)

    def test_la_barra_del_capitan(self):
        r = self.client.get(reverse('panel:competicion'))
        self.assertContains(r, 'Mi equipo')
        self.assertContains(r, 'Competición')
        self.assertContains(r, '<small>Capitán</small>')
        self.assertNotContains(r, 'Inhabilitados')


class RolDelCapitanTests(Datos):
    def test_ser_capitan_basta_para_entrar(self):
        nuevo = Usuario.objects.create_user('nuevo', password='x')
        Capitan.objects.create(usuario=nuevo, equipo=self.b)
        self.assertEqual(roles.rol_de(nuevo), roles.CAPITAN)
        self.assertTrue(nuevo.groups.filter(name=roles.GRUPO_CAPITANES).exists())
        self.client.force_login(nuevo)
        self.assertEqual(self.client.get(reverse('panel:capitan')).status_code, 200)
        self.assertNotIn(Group.objects.get(name=roles.GRUPO_MESA), nuevo.groups.all())
