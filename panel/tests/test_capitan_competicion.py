"""Capitán: la Competición de solo lectura."""

import re

from django.urls import reverse
from django.utils import timezone

from torneo.models import FaseGrupo, Partido

from ..estaticos import css_del_panel, js_del_panel
from .base import CapitanBase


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
        css = css_del_panel()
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
        css = css_del_panel()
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
        css, js = css_del_panel(), js_del_panel()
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
        from ..competicion import tablas_de_estadistica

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
