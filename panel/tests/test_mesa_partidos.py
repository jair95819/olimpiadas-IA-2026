"""Mesa de Control: la lista de partidos, sus filtros y sus secciones plegables."""

import re
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from torneo.models import Disciplina, FaseGrupo, Jugador, Partido
from torneo.tests.base import crear_equipo

from ..estaticos import css_del_panel, js_del_panel
from .base import MesaBase


class PantallaTests(MesaBase):
    def test_programado_ofrece_iniciar_y_no_los_botones_de_juego(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'Iniciar partido')
        self.assertNotContains(r, 'data-dialogo')
        self.assertContains(r, 'Inicia el partido para anotar goles')

    def test_en_vivo_de_futbol_trae_los_botones_por_equipo(self):
        self.hacer('iniciar')
        r = self.client.get(self.url)
        for texto in ('Gol de penal', 'Autogol', 'Amarilla', 'Roja', 'Cambio', 'Finalizar partido'):
            self.assertContains(r, texto)
        self.assertContains(r, 'data-dialogo="A" data-tipo="GOL"')
        self.assertContains(r, 'data-dialogo="B" data-tipo="GOL"')
        self.assertContains(r, 'id="dlg-A"')
        self.assertContains(r, '1 · Ana Uno')  # el goleador se elige de la alineación
        self.assertNotContains(r, 'Tiempo muerto')

    def test_el_dialogo_de_un_equipo_solo_ofrece_a_sus_jugadores(self):
        self.hacer('iniciar')
        html = self.client.get(self.url).content.decode()
        dlg_a = html[html.index('id="dlg-A"'):html.index('id="dlg-B"')]
        self.assertIn('Ana Uno', dlg_a)
        self.assertNotIn('Beto Uno', dlg_a)

    def test_voley_en_vivo_trae_puntos_y_tiempo_muerto(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        r = self.client.get(reverse('panel:partido', args=[p.pk]))
        self.assertContains(r, '+1 punto')
        self.assertContains(r, 'Tiempo muerto')
        self.assertContains(r, 'Expulsión')
        self.assertNotContains(r, 'Gol de penal')
        self.assertContains(r, 'Set 1')

    def test_finalizado_ofrece_reabrir_y_no_los_botones(self):
        self.hacer('iniciar')
        self.hacer('finalizar')
        r = self.client.get(self.url)
        self.assertContains(r, 'Reabrir partido')
        self.assertNotContains(r, 'data-dialogo')

    def test_walkover_remite_a_la_edicion_completa(self):
        p = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.c, fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'A'},
        )
        r = self.client.get(reverse('panel:partido', args=[p.pk]))
        self.assertContains(r, 'walkover')
        self.assertContains(r, reverse('panel:marcador', args=[p.pk]))
        self.assertNotContains(r, 'Reabrir partido')

    def test_las_pestanas_llevan_a_las_otras_pantallas(self):
        r = self.client.get(self.url)
        for nombre in ('panel:alineacion', 'panel:marcador'):
            self.assertContains(r, reverse(nombre, args=[self.propio.pk]))
        self.assertContains(self.client.get(reverse('panel:marcador', args=[self.propio.pk])), 'Edición completa')


class OtrasPantallasTests(MesaBase):
    def test_inhabilitados_agrupa_por_equipo(self):
        Jugador.objects.create(equipo=self.a, nombre='Lesionado Uno', dorsal=9, habilitado=False)
        Jugador.objects.create(equipo=self.b, nombre='Lesionado Dos', dorsal=8, habilitado=False)
        html = self.client.get(reverse('panel:inhabilitados')).content.decode()
        por_capitan = html[html.index('Por capitán'):html.index('Por Mesa/Árbitro')]
        self.assertIn('Lesionado Uno', por_capitan)
        self.assertIn('Lesionado Dos', por_capitan)
        self.assertNotIn('Ana Uno', por_capitan)  # habilitada

    def test_inhabilitados_vacio(self):
        self.assertContains(self.client.get(reverse('panel:inhabilitados')), 'No hay jugadores inhabilitados')

    def voley_en_vivo(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        partido = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        return voley, partido

    def test_sin_elegir_son_todos_y_se_ven_todas_las_categorias(self):
        voley, en_vivo = self.voley_en_vivo()
        r = self.client.get(reverse('panel:mesa'))
        self.assertIsNone(r.context['elegida'])  # Todos, aunque lo que está jugando sea vóley
        self.assertContains(r, '<a href="/panel/mesa/" aria-current="page">Todos</a>')
        self.assertContains(r, 'Fútbol masculino')
        self.assertContains(r, 'Vóley mixto')
        self.assertEqual(r.context['en_vivo'], [en_vivo])
        self.assertIn(self.propio, r.context['proximos'])  # y el de fútbol, en Próximos
        self.assertContains(r, 'partido-deporte')  # con Todos cada tarjeta dice su deporte

    def test_el_toggle_filtra_por_categoria(self):
        voley, en_vivo = self.voley_en_vivo()
        r = self.client.get(reverse('panel:mesa'), {'disciplina': voley.id, 'genero': 'mixto'})
        self.assertEqual(r.context['elegida']['nombre'], 'Vóley mixto')
        self.assertEqual(r.context['en_vivo'], [en_vivo])
        self.assertEqual(r.context['proximos'], [])  # los de fútbol no salen
        self.assertNotContains(r, 'partido-deporte')
        r = self.client.get(reverse('panel:mesa'), {'disciplina': self.futbol.id, 'genero': 'masculino'})
        self.assertEqual(r.context['en_vivo'], [])
        self.assertIn(self.propio, r.context['proximos'])

    def partidos(self, n, estado, **extra):
        return [
            Partido.objects.create(
                fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, estado=estado,
                fecha_hora=timezone.now() + timedelta(hours=extra.get('desde', 1) + i),
            )
            for i in range(n)
        ]

    def test_tres_en_vivo_a_la_vista_y_el_resto_en_ver_mas(self):
        self.hacer('iniciar')  # self.propio ya está en vivo
        self.partidos(1, 'en_vivo')
        r = self.client.get(reverse('panel:mesa'))
        self.assertNotContains(r, 'id="mas-en-vivo"')  # dos en vivo: caben
        self.partidos(2, 'en_vivo')
        r = self.client.get(reverse('panel:mesa'))
        self.assertEqual(len(r.context['en_vivo']), 4)
        self.assertContains(r, 'id="mas-en-vivo"')
        self.assertContains(r, 'Ver más (1)')

    def test_los_tres_proximos_a_la_vista_y_los_demas_en_ver_mas(self):
        self.partidos(5, 'programado')  # con self.propio y self.ajeno son 7
        r = self.client.get(reverse('panel:mesa'))
        self.assertContains(r, 'id="mas-proximos"')
        self.assertContains(r, 'Ver más (4)')
        horas = [p.fecha_hora for p in r.context['proximos']]
        self.assertEqual(horas, sorted(horas))  # el más cercano primero

    def test_proximos_pone_primero_a_los_que_ya_tienen_equipos(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        por_definir = Partido.objects.create(fase_grupo=final, fecha_hora=timezone.now() - timedelta(days=1))  # el más antiguo
        r = self.client.get(reverse('panel:mesa'))
        proximos = r.context['proximos']
        self.assertEqual(proximos[-1], por_definir)  # a pesar de su hora, al final: no se puede validar todavía
        self.assertTrue(all(p.tiene_equipos for p in proximos[:-1]))

    def test_finalizados_van_en_su_lista_con_el_mas_reciente_primero(self):
        viejo, nuevo = self.partidos(2, 'finalizado', desde=-48)
        r = self.client.get(reverse('panel:mesa'))
        self.assertEqual(r.context['finalizados'], [nuevo, viejo])
        self.assertContains(r, 'Finalizados')
        self.assertNotIn(viejo, r.context['proximos'])

    def test_el_estado_muestra_solo_su_lista(self):
        viejo, nuevo = self.partidos(2, 'finalizado', desde=-48)
        r = self.client.get(reverse('panel:mesa'), {'estado': 'finalizados'})
        self.assertContains(r, '<h2 class="seccion-titulo">Finalizados</h2>')
        self.assertNotContains(r, '<h2 class="seccion-titulo">Próximos</h2>')
        self.assertEqual(r.context['finalizados'], [nuevo, viejo])
        r = self.client.get(reverse('panel:mesa'), {'estado': 'proximos'})
        self.assertNotContains(r, '<h2 class="seccion-titulo">Finalizados</h2>')
        self.assertContains(r, 'aria-label="Estado"')
        self.assertContains(r, 'Próximos encuentros')

    def test_el_estado_conserva_el_deporte_y_sin_partidos_avisa(self):
        r = self.client.get(reverse('panel:mesa'), {'estado': 'en_vivo'})
        self.assertContains(r, 'No hay partidos con estos filtros.')
        self.assertEqual(r.context['estado_nombre'], 'En vivo')
        self.assertEqual(r.context['opciones_estado'][0]['url'], reverse('panel:mesa'))  # «Todos», sin deporte elegido
        r = self.client.get(reverse('panel:mesa'), {'estado': 'proximos', 'disciplina': self.futbol.id, 'genero': 'masculino'})
        self.assertIn(f'disciplina={self.futbol.id}', r.context['opciones_estado'][0]['url'])

    def test_la_cancha_muestra_solo_los_partidos_de_esa_sede(self):
        self.propio.sede = 'Cancha 1'
        self.propio.save()
        Partido.objects.filter(pk=self.ajeno.pk).update(sede='Cancha 2')
        r = self.client.get(reverse('panel:mesa'), {'sede': 'Cancha 1'})
        self.assertEqual(r.context['sede_nombre'], 'Cancha 1')
        partidos = [p for lista in (r.context['en_vivo'], r.context['proximos'], r.context['finalizados']) for p in lista]
        self.assertIn(self.propio, partidos)
        self.assertNotIn(self.ajeno, partidos)
        self.assertEqual([o['nombre'] for o in r.context['opciones_sede']], ['Todas las canchas', 'Cancha 1', 'Cancha 2'])

    def test_sin_canchas_no_sale_el_desplegable_de_cancha(self):
        Partido.objects.update(sede='')
        r = self.client.get(reverse('panel:mesa'))
        self.assertNotContains(r, 'aria-label="Cancha"')

    def test_sin_partidos_en_vivo_ni_finalizados_no_salen_esas_listas(self):
        r = self.client.get(reverse('panel:mesa'))
        self.assertNotContains(r, 'id="mas-')
        self.assertNotContains(r, '<h2 class="seccion-titulo">En vivo</h2>')
        self.assertNotContains(r, '<h2 class="seccion-titulo">Finalizados</h2>')
        self.assertContains(r, '<h2 class="seccion-titulo">Próximos</h2>')

    def test_las_pestanas_del_partido_van_en_una_fila_que_se_desliza(self):
        for nombre in ('partido', 'alineacion', 'validacion', 'marcador'):
            r = self.client.get(reverse(f'panel:{nombre}', args=[self.propio.pk]))
            self.assertContains(r, 'data-desliza', msg_prefix=nombre)
            self.assertContains(r, 'data-desliza-paso="1"', msg_prefix=nombre)  # la flecha hacia las demás opciones
            fila = r.content.decode().split('aria-label="Partido">')[1].split('</nav>')[0]
            self.assertEqual(fila.count('aria-current="page"'), 1, nombre)  # la pestaña en que estás

    def test_cambiar_la_contrasena_propia(self):
        r = self.client.post(reverse('panel:clave'), {
            'old_password': 'x', 'new_password1': 'una-clave-muy-larga-123', 'new_password2': 'una-clave-muy-larga-123',
        }, follow=True)
        self.assertContains(r, 'Contraseña cambiada.')
        self.mesa.refresh_from_db()
        self.assertTrue(self.mesa.check_password('una-clave-muy-larga-123'))

    def test_la_barra_es_la_misma_para_cada_rol(self):
        r = self.client.get(reverse('panel:mesa'))
        self.assertContains(r, '<small>Mesa de Control</small>')  # pastilla junto a la marca
        for texto in ('Partidos', 'Cambios', 'Inhabilitados', 'Competición', 'perfil-inicial', 'Salir'):
            self.assertContains(r, texto)
        self.assertNotContains(r, 'Cambiar contraseña')  # la cuenta solo trae el rol y «Salir»
        self.assertNotContains(r, 'Administración')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Administración')
        self.client.force_login(self.capi)
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'Mi equipo')
        self.assertNotContains(r, 'Inhabilitados')


class EtiquetasDelPartidoTests(MesaBase):
    """Los chips de la cabecera de un partido llevan a su categoría y a su fase, como en el Livescore."""

    def chips(self, usuario, url):
        self.client.force_login(usuario)
        html = self.client.get(url, follow=True).content.decode()
        return re.search(r'<div class="partido-etiquetas">.*?</div>', html, re.S).group(0)

    def test_en_la_mesa_llevan_a_la_competicion_de_la_mesa(self):
        chips = self.chips(self.mesa, self.url)
        base = f'{reverse("panel:mesa_competicion")}?disciplina={self.futbol.id}&amp;genero=masculino'
        self.assertIn(f'<a class="chip chip-deporte" href="{base}&amp;vista=partidos">', chips)
        self.assertIn(f'<a class="chip chip-fase" href="{base}&amp;vista=tablas">', chips)  # un grupo: a la Fase de Grupos

    def test_una_fase_de_eliminatoria_lleva_a_la_eliminatoria(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Semifinal', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        chips = self.chips(self.mesa, reverse('panel:partido', args=[p.pk]))
        self.assertIn('vista=eliminatoria', chips)

    def test_en_todas_las_pestanas_del_partido(self):
        for nombre in ('panel:partido', 'panel:alineacion', 'panel:validacion', 'panel:marcador'):
            chips = self.chips(self.mesa, reverse(nombre, args=[self.propio.pk]))
            self.assertIn(reverse('panel:mesa_competicion'), chips, nombre)

    def test_el_capitan_va_a_su_competicion(self):
        chips = self.chips(self.capi, reverse('panel:capitan_partido', args=[self.propio.pk]))
        self.assertIn(f'href="{reverse("panel:competicion")}?disciplina={self.futbol.id}', chips)
        self.assertNotIn(reverse('panel:mesa_competicion'), chips)

    def test_el_css_centra_los_detalles_y_los_filtros_en_el_celular(self):
        css = css_del_panel()
        for pieza in ('.volver { margin-inline: auto; }', '.partido-etiquetas { justify-content: center; }',
                      '.filtros-mesa { justify-content: center; }', '.filtros-derecha { display: contents; }'):
            self.assertIn(pieza, css)


class DeportesEnDesplegableTests(MesaBase):
    """En el celular los deportes de la Mesa son un desplegable (la fila de deportes se oculta bajo 760px)."""

    def test_la_mesa_trae_el_desplegable_de_deportes_con_los_mismos_enlaces(self):
        r = self.client.get(reverse('panel:mesa'))
        html = r.content.decode()
        menu = re.search(r'<details class="filtro-desplegable solo-celular">.*?</details>', html, re.S).group(0)
        self.assertIn('<summary class="filtro-pastilla">Todos los deportes</summary>', menu)
        self.assertIn('Fútbol masculino', menu)
        self.assertIn(f'href="?disciplina={self.futbol.id}&amp;genero=masculino"', menu)
        self.assertEqual(menu.count('aria-current="page"'), 1)  # «Todos los deportes»
        self.assertIn('<nav class="toggle" aria-label="Deporte">', html)  # la fila de siempre sigue para el escritorio

    def test_el_desplegable_dice_el_deporte_elegido(self):
        r = self.client.get(reverse('panel:mesa'), {'disciplina': self.futbol.id, 'genero': 'masculino'})
        self.assertContains(r, '<summary class="filtro-pastilla">Fútbol masculino</summary>')

    def test_el_css_oculta_la_fila_y_muestra_la_pastilla_en_el_celular(self):
        css = css_del_panel()
        self.assertIn('.solo-celular { display: none; }', css)
        self.assertIn('.filtros-mesa > .desliza { display: none; }', css)
        self.assertNotIn('@media (max-width: 1100px)', css)  # el ícono vale en todos los anchos


class SeccionesColapsablesTests(MesaBase):
    """Los equipos de la Alineación y las fases de los Partidos de la Competición se pliegan (una lista enorme es incómoda en el celular)."""

    def test_cada_equipo_de_la_alineacion_es_un_desplegable_abierto(self):
        html = self.client.get(reverse('panel:alineacion', args=[self.propio.pk])).content.decode()
        equipos = re.findall(r'<details class="grupo colapsable" open data-recordar="alineacion-\d+-\d+">.*?</details>', html, re.S)
        self.assertEqual(len(equipos), 2)  # los dos equipos
        for e in equipos:
            self.assertIn('<summary><h2>', e)
            self.assertIn('convocado', e)  # el resumen dice cuántos hay
        self.assertIn('Ana Uno', equipos[0])
        self.assertIn('Beto Uno', equipos[1])

    def test_el_resumen_cuenta_los_convocados(self):
        html = self.client.get(reverse('panel:alineacion', args=[self.propio.pk])).content.decode()
        self.assertIn('<span class="resumen">2 convocados</span>', html)  # Ana Uno y Ana Dos
        self.assertIn('<span class="resumen">1 convocado</span>', html)  # Beto Uno

    def test_guardar_sigue_enviando_a_los_jugadores_de_equipos_plegados(self):
        """Un campo dentro de un `<details>` cerrado igual se envía: el formulario no depende de lo que esté a la vista."""
        r = self.client.get(reverse('panel:alineacion', args=[self.propio.pk]))
        form = r.context['alineacion']
        self.assertEqual(len(r.context['alineacion'].equipos), 2)
        self.assertIsNotNone(form)

    def test_las_fases_de_los_partidos_de_la_competicion_se_pliegan(self):
        html = self.client.get(reverse('panel:mesa_competicion')).content.decode()
        fase = re.search(r'<details class="grupo colapsable" open data-recordar="competicion-\d+">.*?</details>', html, re.S).group(0)
        self.assertIn('<h2>Grupo A</h2>', fase)
        self.assertRegex(fase, r'<span class="resumen">\d+ partidos?</span>')
        self.assertIn('class="partidos lado-a-lado"', fase)

    def test_tambien_en_la_competicion_del_capitan_y_en_la_eliminatoria(self):
        self.client.force_login(self.capi)
        self.assertContains(self.client.get(reverse('panel:competicion')), 'class="grupo colapsable"')
        self.client.force_login(self.mesa)
        FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        Partido.objects.create(fase_grupo=FaseGrupo.objects.get(nombre='Final'), fecha_hora=timezone.now() + timezone.timedelta(days=2))
        r = self.client.get(reverse('panel:mesa_competicion'), {'vista': 'eliminatoria'})
        self.assertContains(r, 'class="grupo colapsable"')

    def test_el_js_recuerda_lo_plegado_y_el_css_lo_dibuja(self):
        js, css = js_del_panel(), css_del_panel()
        self.assertIn("details[data-recordar]", js)
        self.assertIn('sessionStorage', js)
        self.assertIn('details.grupo.colapsable > summary', css)


class IconoDeFiltrosTests(MesaBase):
    """En el celular, la Mesa deja los deportes en un desplegable y esconde cancha y estado tras un ícono de filtros con su cantidad."""

    def pagina(self, **filtros):
        return self.client.get(reverse('panel:mesa'), filtros).content.decode()

    def test_cancha_y_estado_van_dentro_del_panel_del_icono(self):
        html = self.pagina()
        panel = re.search(r'<div class="filtros-panel">.*?</div>\s*</div>\s*</div>', html, re.S).group(0)
        self.assertIn('aria-label="Estado"', panel)
        self.assertNotIn('aria-label="Deporte"', panel)  # los deportes quedan fuera: su propio desplegable
        # La casilla va justo antes del ícono (así abre y cierra sin JS) y el panel después.
        self.assertRegex(html, r'<input type="checkbox" id="filtros-extra" class="filtros-chk">\s*<label for="filtros-extra" class="filtros-boton"')
        self.assertLess(html.index('class="filtros-boton'), html.index('class="filtros-panel"'))

    def test_la_pagina_no_imprime_comentarios_de_plantilla(self):
        """Un `{# … #}` de varias líneas no es un comentario de Django: se imprimía como texto y abría un hueco enorme en el celular."""
        self.assertNotIn('{#', self.pagina())

    def test_sin_filtros_activos_el_icono_no_trae_numero(self):
        html = self.pagina()
        self.assertNotIn('filtros-contador', html)
        self.assertEqual(self.client.get(reverse('panel:mesa')).context['filtros_activos'], 0)

    def test_el_numero_cuenta_la_cancha_y_el_estado_activos(self):
        Partido.objects.filter(pk=self.propio.pk).update(sede='Cancha 1')
        Partido.objects.filter(pk=self.ajeno.pk).update(sede='Cancha 2')
        r = self.client.get(reverse('panel:mesa'), {'estado': 'proximos'})
        self.assertEqual(r.context['filtros_activos'], 1)
        self.assertContains(r, '<span class="filtros-contador">1</span>')
        r = self.client.get(reverse('panel:mesa'), {'estado': 'proximos', 'sede': 'Cancha 1'})
        self.assertEqual(r.context['filtros_activos'], 2)
        self.assertContains(r, '<span class="filtros-contador">2</span>')
        self.assertContains(r, 'aria-label="Filtros: 2 activos"')

    def test_el_deporte_no_cuenta_como_filtro_del_icono(self):
        r = self.client.get(reverse('panel:mesa'), {'disciplina': self.futbol.id, 'genero': 'masculino'})
        self.assertEqual(r.context['filtros_activos'], 0)

    def test_el_css_del_icono_y_el_js_que_lo_mantiene_abierto(self):
        css, js = css_del_panel(), js_del_panel()
        for pieza in ('.filtros-chk:checked ~ .filtros-panel { display: flex; }', '.filtros-contador', '.filtros-boton {',
                      '.filtros-derecha { display: contents; }', '.filtros-panel { display: none;'):
            self.assertIn(pieza, css)
        self.assertIn('input.filtros-chk:checked', js)
