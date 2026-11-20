"""Pantallas del capitán: su equipo, la alineación y los cambios de cada partido, habilitar/inhabilitar jugadores y la
competición. Un capitán solo toca lo de su equipo."""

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

    def test_la_pestana_solo_esta_en_mi_equipo(self):
        self.varios_deportes()
        for nombre in ('panel:capitan_jugadores', 'panel:capitan_resultados'):
            self.assertNotContains(self.client.get(reverse(nombre)), 'Todos los deportes')

    def test_no_se_puede_mirar_el_equipo_de_otro(self):
        r = self.client.get(reverse('panel:capitan'), {'equipo': self.c.id})  # un equipo que no es suyo: cae en el suyo
        self.assertEqual(r.context['equipo'], self.a)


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
        self.assertContains(r, 'class="propia"')
        self.assertContains(r, 'DF')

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
