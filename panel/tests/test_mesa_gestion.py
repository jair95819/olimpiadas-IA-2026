"""Mesa de Control: la gestión de un partido con botones, el reloj en pantalla e iniciar con alineaciones."""

from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido
from torneo.tests.base import crear_equipo

from .base import MesaBase


class BotonesTests(MesaBase):
    def test_un_gol_con_su_goleador_se_ve_en_la_pantalla_y_en_el_api_publico(self):
        self.hacer('iniciar')
        r = self.hacer('incidencia', lado='A', tipo='GOL', jugador=self.a1.id, asistencia=self.a2.id)
        self.assertContains(r, 'Registrado: gol.')
        self.assertContains(r, 'Asistencia: Ana Dos')
        self.assertEqual(self.releer().detalle['goles_a'], 1)
        api = self.client.get(reverse('partido-detail', args=[self.propio.pk])).json()  # lo que consume el Livescore
        self.assertEqual(api['detalle']['goles_a'], 1)
        self.assertEqual(api['detalle']['incidencias'][0]['jugador'], self.a1.id)

    def test_un_error_avisa_y_no_guarda(self):
        self.hacer('iniciar')
        r = self.hacer('incidencia', lado='A', tipo='GOL', jugador=self.b1.id)  # jugador del rival
        self.assertContains(r, 'aviso-flotante error')
        self.assertEqual(self.releer().detalle['goles_a'], 0)

    def test_los_avisos_son_pop_ups_los_de_exito_se_cierran_solos_a_los_5_segundos(self):
        r = self.hacer('iniciar')
        self.assertContains(r, 'class="aviso-flotante success" data-cierra="5000"')
        self.assertContains(r, 'Partido iniciado.')
        r = self.hacer('incidencia', lado='A', tipo='GOL')
        self.assertContains(r, 'Registrado: gol.')
        self.assertNotContains(r, 'class="mensajes"')  # ya no es una franja que empuja la página

    def test_los_avisos_de_error_esperan_a_que_se_cierren(self):
        self.hacer('iniciar')
        r = self.hacer('incidencia', lado='A', tipo='GOL', jugador=self.b1.id)  # jugador del rival
        self.assertContains(r, '<div class="aviso-flotante error">')  # sin data-cierra
        self.assertContains(r, 'aria-label="Cerrar aviso"')

    def con_un_suplente(self):
        suplente = Jugador.objects.create(equipo=self.a, nombre='Ana Tres', dorsal=3)
        Alineacion.objects.create(partido=self.propio, jugador=suplente, titular=False)
        return suplente

    def test_el_cuadro_ofrece_para_anotar_solo_a_los_de_la_cancha_y_para_entrar_solo_a_la_banca(self):
        suplente = self.con_un_suplente()
        self.hacer('iniciar')
        html = self.client.get(self.url).content.decode()
        cuadro = html[html.index('id="dlg-A"'):html.index('id="dlg-B"')]
        self.assertIn(f'<option value="{self.a1.id}" data-cancha="1">', cuadro)  # titular: en la cancha
        self.assertIn(f'<option value="{suplente.id}">', cuadro)  # suplente: sin la marca (panel.js lo oculta al anotar o asistir)
        self.assertNotIn(f'<option value="{suplente.id}" data-cancha', cuadro)
        entra = cuadro[cuadro.index('name="entra"'):]
        entra = entra[:entra.index('</select>')]
        self.assertIn(f'value="{suplente.id}"', entra)  # entra: solo la banca
        self.assertNotIn(f'value="{self.a1.id}"', entra)
        self.assertIn('un suplente que no ha entrado solo puede ser amonestado', cuadro)

    def test_un_suplente_no_anota_por_los_botones_pero_si_puede_ser_amonestado(self):
        suplente = self.con_un_suplente()
        self.hacer('iniciar')
        r = self.hacer('incidencia', lado='A', tipo='GOL', jugador=suplente.id)
        self.assertContains(r, 'solo puede ser amonestado')
        self.assertEqual(self.releer().detalle['goles_a'], 0)
        r = self.hacer('incidencia', lado='A', tipo='AMARILLA', jugador=suplente.id)
        self.assertContains(r, 'Registrado: tarjeta amarilla.')

    def test_sin_iniciar_no_se_anota(self):
        r = self.hacer('incidencia', lado='A', tipo='GOL')
        self.assertContains(r, 'inícialo primero')

    def test_la_x_de_una_incidencia_de_futbol_abre_el_cuadro_de_anular(self):
        self.hacer('iniciar')
        self.hacer('incidencia', lado='A', tipo='GOL')
        html = self.client.get(self.url).content.decode()
        self.assertIn('data-anular', html)
        self.assertIn('id="dlg-anular"', html)
        self.assertNotIn('name="accion" value="quitar"', html)  # en fútbol ya no se borra
        for razon in ('Falta previa al gol', 'Mano', 'Fuera de juego', 'Revisión VAR'):
            self.assertIn(razon, html)

    def test_anular_un_gol_muestra_la_anulacion_con_su_razon_y_tacha_el_gol(self):
        from torneo.gestion import token_de

        self.hacer('iniciar')
        self.hacer('incidencia', lado='A', tipo='GOL', jugador=self.a1.id)
        token = token_de(self.releer().detalle['incidencias'][0], 0)
        r = self.hacer('anular', token=token, razon='FUERA_DE_JUEGO')
        self.assertContains(r, 'Gol anulado.')  # el aviso
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['incidencias'][0].get('anulada')), (0, True))
        self.assertEqual((d['incidencias'][1]['tipo'], d['incidencias'][1]['razon']), ('ANULACION', 'FUERA_DE_JUEGO'))
        html = self.client.get(self.url).content.decode()
        self.assertIn('Gol anulado', html)
        self.assertIn('Fuera de juego', html)
        self.assertIn('class="anulada"', html)  # la incidencia original, tachada
        self.assertEqual(html.count('data-anular'), 0)  # ya no hay nada más que anular

    def test_anular_con_una_razon_que_no_corresponde_avisa(self):
        from torneo.gestion import token_de

        self.hacer('iniciar')
        self.hacer('incidencia', lado='A', tipo='AMARILLA', jugador=self.a1.id)
        r = self.hacer('anular', token=token_de(self.releer().detalle['incidencias'][0], 0), razon='MANO')
        self.assertContains(r, 'no corresponde')
        self.assertNotIn('anulada', self.releer().detalle['incidencias'][0])

    def test_en_voley_la_x_sigue_quitando(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'), fecha_hora=timezone.now(),
        )
        accion = reverse('panel:accion', args=[p.pk])
        self.client.post(accion, {'accion': 'iniciar', 'forzar': '1'})
        self.client.post(accion, {'accion': 'incidencia', 'lado': 'A', 'tipo': 'TIEMPO'})
        html = self.client.get(reverse('panel:partido', args=[p.pk])).content.decode()
        self.assertIn('name="accion" value="quitar"', html)
        self.assertNotIn('data-anular', html)
        from torneo.gestion import token_de

        r = self.client.post(accion, {'accion': 'quitar', 'token': token_de(Partido.objects.get(pk=p.pk).detalle['incidencias'][0], 0)}, follow=True)
        self.assertContains(r, 'Incidencia quitada.')
        self.assertEqual(Partido.objects.get(pk=p.pk).detalle['incidencias'], [])

    def test_penal_es_una_accion_del_partido_y_no_suma_goles(self):
        html = self.client.get(self.url).content.decode()
        self.hacer('iniciar')
        html = self.client.get(self.url).content.decode()
        self.assertIn('data-tipo="PENAL_SANCIONADO"', html)
        dialogo = html[html.index('id="dlg-A"'):html.index('id="dlg-B"')]
        self.assertNotIn('data-solo="GOL PENAL PENAL_SANCIONADO', dialogo)  # el penal no pide jugador: es del equipo
        r = self.hacer('incidencia', lado='B', tipo='PENAL_SANCIONADO')
        self.assertContains(r, 'Registrado: penal.')
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['goles_b'], d['incidencias'][0]['tipo']), (0, 0, 'PENAL_SANCIONADO'))

    def test_la_lista_de_incidencias_lleva_el_inicio_y_el_fin_de_cada_tiempo(self):
        self.hacer('iniciar')
        self.hacer('incidencia', lado='A', tipo='GOL')
        self.hacer('primer_tiempo')
        self.hacer('segundo_tiempo')
        html = self.client.get(self.url).content.decode()
        lista = html[html.index('<h2>Incidencias</h2>'):]
        posiciones = [lista.index(t) for t in ('Inicio del partido', 'Gol', 'Fin del primer tiempo', 'Inicio del segundo tiempo')]
        self.assertEqual(posiciones, sorted(posiciones))  # en orden
        self.assertNotIn('Fin del partido', lista)  # aún no termina
        self.hacer('finalizar')
        self.assertIn('Fin del partido', self.client.get(self.url).content.decode())

    def test_finalizar_y_reabrir(self):
        self.hacer('iniciar')
        self.hacer('incidencia', lado='B', tipo='GOL')
        self.assertContains(self.hacer('finalizar'), 'Partido finalizado.')
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', self.b.id))
        self.hacer('reabrir')
        self.assertEqual(self.releer().estado, 'en_vivo')

    def test_el_diálogo_de_finalizar_pide_ganador_si_hay_empate_en_eliminatoria(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(), estado='en_vivo')
        r = self.client.get(reverse('panel:partido', args=[p.pk]))
        self.assertContains(r, 'ganador por penales')
        self.assertNotContains(self.client.get(self.url), 'ganador por penales')  # en grupos no

    def test_puntos_de_voley(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        url = reverse('panel:accion', args=[p.pk])
        for _ in range(3):
            self.client.post(url, {'accion': 'punto', 'lado': 'A', 'delta': 1})
        r = self.client.post(url, {'accion': 'punto', 'lado': 'A', 'delta': -1}, follow=True)
        self.assertContains(r, 'Punto quitado.')
        self.assertEqual(Partido.objects.get(pk=p.pk).detalle['parciales'], [{'set': 1, 'puntos_a': 2, 'puntos_b': 0}])
        self.assertContains(r, 'Puntos por set')

    def test_puntos_por_set_es_una_tabla_horizontal_con_una_fila_por_equipo(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        url = reverse('panel:accion', args=[p.pk])
        for lado, veces in (('A', 3), ('B', 2)):
            for _ in range(veces):
                self.client.post(url, {'accion': 'punto', 'lado': lado, 'delta': 1})
        html = self.client.get(reverse('panel:partido', args=[p.pk])).content.decode()
        tabla = html[html.index('<table class="tabla-sets">'):html.index('</table>')]
        # encabezado: Equipo y los tres sets, en ese orden
        orden = [tabla.index(t) for t in ('Equipo', '1er set', '2do set', '3er set')]
        self.assertEqual(orden, sorted(orden))
        self.assertIn('<th scope="col" class="actual">1er set', tabla)  # el set en juego
        # una fila por equipo, con sus puntos en cada set (– donde aún no se juega)
        filas = tabla[tabla.index('<tbody>'):].split('<tr>')[1:]
        self.assertEqual(len(filas), 2)
        self.assertIn('País 7', filas[0])
        self.assertIn('País 8', filas[1])
        self.assertEqual([c.split('</span>')[0].split('>')[-1] for c in filas[0].split('<td')[1:]], ['3', '–', '–'])
        self.assertEqual([c.split('</span>')[0].split('>')[-1] for c in filas[1].split('<td')[1:]], ['2', '–', '–'])

    def test_acciones_raras(self):
        self.assertContains(self.hacer('volar'), 'Acción desconocida')
        self.hacer('iniciar')
        self.assertContains(self.hacer('adicional', tiempo='abc'), 'no es válido')

    def test_next_solo_acepta_rutas_del_propio_sitio(self):
        r = self.client.post(self.accion, {'accion': 'iniciar', 'next': 'https://malo.example/robo'})
        self.assertRedirects(r, self.url)
        r = self.client.post(self.accion, {'accion': 'reabrir', 'next': reverse('panel:cambios')})
        self.assertRedirects(r, reverse('panel:cambios'))

    def test_solo_post(self):
        self.assertEqual(self.client.get(self.accion).status_code, 405)

    def test_el_capitan_no_puede_anotar(self):
        self.client.force_login(self.capi)
        r = self.client.post(self.accion, {'accion': 'iniciar'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.releer().estado, 'programado')


class IniciarConAlineacionesTests(MesaBase):
    """Un partido empieza con las dos alineaciones validadas; si faltan, la Mesa puede iniciarlo de todos modos."""

    def iniciar(self, **extra):
        return self.client.post(self.accion, {'accion': 'iniciar', **extra}, follow=True)

    def test_sin_alineaciones_validadas_no_inicia(self):
        r = self.iniciar()
        self.assertContains(r, 'Falta validar la alineación de País 1 y País 2')
        self.assertEqual(self.releer().estado, 'programado')

    def test_con_una_sola_validada_dice_cual_falta(self):
        gestion.verificar(self.propio, self.a, self.mesa)
        r = self.iniciar()
        self.assertContains(r, 'Falta validar la alineación de País 2')
        self.assertNotContains(r, 'País 1 y País 2')

    def test_de_todos_modos(self):
        self.assertContains(self.iniciar(forzar='1'), 'Partido iniciado.')
        self.assertEqual(self.releer().estado, 'en_vivo')

    def test_con_las_dos_validadas_inicia_directo(self):
        gestion.verificar(self.propio, self.a, self.mesa)
        gestion.verificar(self.propio, self.b, self.mesa)
        self.assertContains(self.iniciar(), 'Partido iniciado.')

    def test_la_pantalla_pide_confirmar_si_faltan(self):
        r = self.client.get(self.url)
        self.assertContains(r, 'data-abrir="dlg-iniciar"')
        self.assertContains(r, 'Iniciar de todos modos')
        self.assertContains(r, 'Ir a validar')
        gestion.verificar(self.propio, self.a, self.mesa)
        gestion.verificar(self.propio, self.b, self.mesa)
        r = self.client.get(self.url)
        self.assertNotContains(r, 'dlg-iniciar')
        self.assertContains(r, 'Iniciar partido')


class RelojPantallaTests(MesaBase):
    """El reloj de fútbol: debajo de la sede, con los botones de cada tiempo y el tiempo adicional que da el árbitro."""

    def en_vivo(self):
        self.hacer('iniciar')
        return self.client.get(self.url).content.decode()

    def test_iniciar_pone_a_correr_el_reloj_justo_debajo_de_la_sede(self):
        html = self.en_vivo()
        self.assertEqual(self.releer().detalle['reloj']['fin_1t'], None)
        self.assertIn('data-reloj="', html)
        self.assertRegex(html, r'data-reloj-texto>00:0\d<')  # recién iniciado: 00:0x, con segundos
        self.assertLess(html.index('class="partido-sede'), html.index('class="reloj-partido"'))
        self.assertLess(html.index('class="reloj-partido"'), html.index('class="partido-equipos"'))

    def test_sin_iniciar_no_hay_reloj(self):
        self.assertNotContains(self.client.get(self.url), 'reloj-partido')

    def test_los_botones_siguen_el_tiempo_del_partido(self):
        html = self.en_vivo()
        self.assertIn('Finalizar primer tiempo', html)
        self.assertIn('Finalizar partido', html)
        self.assertNotIn('Iniciar segundo tiempo', html)

        self.assertContains(self.hacer('primer_tiempo'), 'Primer tiempo finalizado.')
        html = self.client.get(self.url).content.decode()
        self.assertIn('Iniciar segundo tiempo', html)
        self.assertIn('Entretiempo', html)
        self.assertNotIn('Finalizar primer tiempo', html)

        self.assertContains(self.hacer('segundo_tiempo'), 'Segundo tiempo iniciado.')
        html = self.client.get(self.url).content.decode()
        self.assertIn('class="reloj-periodo">2T', html)
        self.assertIn('Finalizar partido', html)
        self.assertNotIn('Iniciar segundo tiempo', html)

    def test_el_segundo_tiempo_no_empieza_sin_terminar_el_primero(self):
        self.hacer('iniciar')
        self.assertContains(self.hacer('segundo_tiempo'), 'después de finalizar el primero')

    def test_el_tiempo_adicional_se_configura_con_mas_y_menos(self):
        self.hacer('iniciar')
        self.assertContains(self.hacer('adicional', tiempo=1, delta=1), 'Tiempo adicional del 1.º tiempo: +1 min.')
        self.hacer('adicional', tiempo=1, delta=1)
        self.assertEqual(self.releer().detalle['reloj']['adicional_1t'], 2)
        self.assertContains(self.client.get(self.url), 'Adicional +2')  # junto al reloj
        self.hacer('adicional', tiempo=1, delta=-1)
        self.assertEqual(self.releer().detalle['reloj']['adicional_1t'], 1)
        self.hacer('adicional', tiempo=2, delta=1)
        self.assertEqual(self.releer().detalle['reloj']['adicional_2t'], 1)
        self.hacer('adicional', tiempo=2, delta=-1)  # vuelve a 0
        self.assertContains(self.hacer('adicional', tiempo=2, delta=-1), 'va de 0 a')  # y de ahí no baja

    def test_el_minuto_ya_no_se_escribe(self):
        html = self.en_vivo()
        self.assertNotIn('name="minuto"', html)  # ni en las ventanas de incidencia ni en el buzón de cambios
        self.assertIn('minuto del reloj', html)

    def test_lo_que_se_postee_como_minuto_se_ignora_y_sale_del_reloj(self):
        self.hacer('iniciar')
        self.hacer('incidencia', lado='A', tipo='GOL', minuto=25)
        self.assertEqual(self.releer().detalle['incidencias'][0]['minuto'], 1)

    def test_un_cambio_registrado_desde_el_buzon_toma_el_minuto_del_reloj(self):
        self.hacer('iniciar')
        a3 = Jugador.objects.create(equipo=self.a, nombre='Ana Tres', dorsal=3)
        Alineacion.objects.create(partido=self.propio, jugador=a3, titular=False)
        c = CambioEnviado.objects.create(partido=self.propio, equipo=self.a, sale=self.a1, entra=a3)
        self.assertNotContains(self.client.get(reverse('panel:cambios')), 'name="minuto"')
        self.hacer('cambio_registrar', cambio=c.id)
        self.assertEqual(self.releer().detalle['incidencias'][0]['minuto'], 1)

    def test_finalizar_detiene_el_reloj_y_la_lista_lo_muestra_en_vivo(self):
        self.hacer('iniciar')
        self.assertContains(self.client.get(reverse('panel:mesa')), 'En vivo · <span data-reloj=')
        self.hacer('finalizar')
        self.assertIsNotNone(self.releer().detalle['reloj']['fin'])
        self.assertNotContains(self.client.get(self.url), 'reloj-partido')  # terminado: ya no hay reloj que seguir

    def test_el_voley_no_tiene_reloj(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'), fecha_hora=timezone.now(),
        )
        self.client.post(reverse('panel:accion', args=[p.pk]), {'accion': 'iniciar', 'forzar': '1'})
        self.assertNotIn('reloj', Partido.objects.get(pk=p.pk).detalle)
        r = self.client.get(reverse('panel:partido', args=[p.pk]))
        self.assertNotContains(r, 'reloj-partido')
        self.assertNotContains(r, 'Finalizar primer tiempo')
        self.assertContains(self.client.post(reverse('panel:accion', args=[p.pk]), {'accion': 'primer_tiempo'}, follow=True), 'El reloj es de fútbol')

    def test_la_api_publica_entrega_el_reloj_para_el_livescore(self):
        self.hacer('iniciar')
        d = self.client.get(reverse('partido-detail', args=[self.propio.pk])).json()['detalle']
        self.assertEqual(set(d['reloj']), {'inicio_1t', 'fin_1t', 'inicio_2t', 'fin', 'adicional_1t', 'adicional_2t'})
