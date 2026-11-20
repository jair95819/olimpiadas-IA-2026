"""Capitán: Mi equipo, el próximo partido y la elección de equipo."""

import re

from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, Disciplina, FaseGrupo, Jugador, Partido
from torneo.tests.base import crear_equipo

from .. import roles
from ..estaticos import css_del_panel
from ..models import Capitan
from .base import CapitanBase, Datos, Usuario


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
        css = css_del_panel()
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


class RolDelCapitanTests(Datos):
    def test_ser_capitan_basta_para_entrar(self):
        nuevo = Usuario.objects.create_user('nuevo', password='x')
        Capitan.objects.create(usuario=nuevo, equipo=self.b)
        self.assertEqual(roles.rol_de(nuevo), roles.CAPITAN)
        self.assertTrue(nuevo.groups.filter(name=roles.GRUPO_CAPITANES).exists())
        self.client.force_login(nuevo)
        self.assertEqual(self.client.get(reverse('panel:capitan')).status_code, 200)
        self.assertNotIn(Group.objects.get(name=roles.GRUPO_MESA), nuevo.groups.all())
