"""Pantallas de la Mesa de Control: gestión de un partido con botones, verificación de alineaciones, buzón de cambios."""

from datetime import timedelta

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido, VerificacionAlineacion
from torneo.tests import crear_equipo

from .tests import Datos, Usuario


class MesaBase(Datos):
    """Un partido de fútbol con alineaciones y uno de vóley, y la Mesa dentro."""

    def setUp(self):
        self.client.force_login(self.mesa)
        self.a1 = Jugador.objects.create(equipo=self.a, nombre='Ana Uno', dorsal=1)
        self.a2 = Jugador.objects.create(equipo=self.a, nombre='Ana Dos', dorsal=2)
        self.b1 = Jugador.objects.create(equipo=self.b, nombre='Beto Uno', dorsal=1)
        for j in (self.a1, self.a2, self.b1):
            Alineacion.objects.create(partido=self.propio, jugador=j, titular=True)
        self.url = reverse('panel:partido', args=[self.propio.pk])
        self.accion = reverse('panel:accion', args=[self.propio.pk])

    def hacer(self, accion, **datos):
        if accion == 'iniciar':
            datos.setdefault('forzar', '1')  # estas pruebas no validan alineaciones; la regla tiene sus propios tests
        return self.client.post(self.accion, {'accion': accion, **datos}, follow=True)

    def releer(self):
        return Partido.objects.get(pk=self.propio.pk)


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


class AlineacionPantallaTests(MesaBase):
    def formulario(self, **extra):
        datos = {f'a-j{j.id}': rol for j, rol in ((self.a1, 'titular'), (self.a2, 'suplente'), (self.b1, 'titular'))}
        return self.client.post(reverse('panel:alineacion', args=[self.propio.pk]), {**datos, **extra}, follow=True)

    def test_ya_no_se_verifica_a_mano(self):
        r = self.formulario(verificar='A')  # el botón «Guardar y verificar» ya no existe
        self.assertContains(r, 'Alineación guardada')
        self.assertFalse(VerificacionAlineacion.objects.exists())
        self.assertNotContains(self.client.get(reverse('panel:alineacion', args=[self.propio.pk])), 'Guardar y verificar')
        r = self.client.post(self.accion, {'accion': 'verificar', 'lado': 'A'}, follow=True)
        self.assertContains(r, 'Acción desconocida')
        self.assertFalse(VerificacionAlineacion.objects.exists())

    def test_guardar_avisa_de_los_convocados_sin_dni_ni_codigo(self):
        self.a1.dni = '70000001'
        self.a1.save()
        r = self.formulario()
        (aviso,) = [str(m) for m in r.context['messages'] if m.level_tag == 'warning']
        self.assertIn('Sin DNI ni código registrado', aviso)
        self.assertIn('Ana Dos', aviso)  # A2 no tiene ninguno
        self.assertIn('Beto Uno', aviso)
        self.assertNotIn('Ana Uno', aviso)  # A1 sí

    def test_un_jugador_validado_se_ve_marcado_y_bloqueado(self):
        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001')
        gestion.escanear(self.propio, '70000001', self.mesa)
        r = self.client.get(reverse('panel:alineacion', args=[self.propio.pk]))
        self.assertContains(r, '✓ Validado')
        self.assertContains(r, f'<select name="a-j{self.a1.id}" disabled')
        self.assertContains(r, f'<select name="a-j{self.a2.id}"')  # el otro sigue libre
        self.assertNotContains(r, f'<select name="a-j{self.a2.id}" disabled')

    def test_la_pantalla_del_partido_y_la_lista_muestran_el_estado(self):
        gestion.verificar(self.propio, self.a, self.mesa)
        r = self.client.get(self.url)
        # La validada es el nombre con un check verde a su derecha (sin la frase); la otra, el nombre con «Sin validar»
        self.assertContains(r, 'aria-label="Alineación validada"', count=1)
        self.assertNotContains(r, ': alineación')  # ni «País: alineación validada» ni «…sin validar»
        self.assertContains(r, 'Sin validar', count=1)
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Alineaciones 1/2 validadas')

    def test_la_validacion_muestra_el_check_junto_al_nombre_y_no_la_frase(self):
        gestion.verificar(self.propio, self.a, self.mesa)
        r = self.client.get(reverse('panel:validacion', args=[self.propio.pk]))
        self.assertContains(r, 'aria-label="Alineación validada"', count=1)
        self.assertNotContains(r, 'Lista para jugar')
        self.assertContains(r, 'Reabrir alineación')  # el botón sigue

    def test_un_inhabilitado_se_ve_marcado_y_no_se_puede_elegir(self):
        lesionado = Jugador.objects.create(equipo=self.a, nombre='Lesionado Tres', dorsal=3, habilitado=False)
        r = self.client.get(reverse('panel:alineacion', args=[self.propio.pk]))
        self.assertContains(r, 'Inhabilitado')
        self.assertContains(r, f'name="a-j{lesionado.id}"')
        self.assertContains(r, f'<select name="a-j{lesionado.id}" disabled')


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


class OtrasPantallasTests(MesaBase):
    def test_inhabilitados_agrupa_por_equipo(self):
        Jugador.objects.create(equipo=self.a, nombre='Lesionado Uno', dorsal=9, habilitado=False)
        Jugador.objects.create(equipo=self.b, nombre='Lesionado Dos', dorsal=8, habilitado=False)
        r = self.client.get(reverse('panel:inhabilitados'))
        self.assertContains(r, 'Lesionado Uno')
        self.assertContains(r, 'Lesionado Dos')
        self.assertNotContains(r, 'Ana Uno')  # habilitada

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
        for texto in ('Partidos', 'Cambios', 'Inhabilitados', 'perfil-inicial', 'Cambiar contraseña', 'Salir'):
            self.assertContains(r, texto)
        self.assertNotContains(r, 'Administración')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Administración')
        self.client.force_login(self.capi)
        r = self.client.get(reverse('panel:capitan'))
        self.assertContains(r, 'Mi equipo')
        self.assertNotContains(r, 'Inhabilitados')


class EscanerPantallaTests(MesaBase):
    """La pantalla de Validación: el lector escribe el código y la Mesa ve al instante si el jugador quedó validado."""

    def setUp(self):
        super().setUp()
        Jugador.objects.filter(pk=self.a1.pk).update(dni='70000001')
        Jugador.objects.filter(pk=self.a2.pk).update(codigo='U0002')
        Jugador.objects.filter(pk=self.b1.pk).update(dni='70000011')
        self.b2 = Jugador.objects.create(equipo=self.b, nombre='Beto Dos', dorsal=2, dni='70000012')
        self.validacion = reverse('panel:validacion', args=[self.propio.pk])

    def escanear(self, codigo):
        return self.client.post(self.accion, {'accion': 'escanear', 'codigo': codigo, 'next': self.validacion}, follow=True)

    def test_la_pantalla_trae_el_campo_del_lector_y_las_zonas_que_se_actualizan(self):
        r = self.client.get(self.validacion)
        self.assertContains(r, 'Escanea el DNI o el código de estudiante')
        self.assertContains(r, 'data-escaner')
        self.assertContains(r, 'data-escaner-input')
        self.assertNotContains(r, 'autofocus')  # el campo se enfoca con JS, salvo en celulares (abriría el teclado)
        self.assertContains(r, 'data-region="resultado"')
        self.assertContains(r, 'data-region="equipos"')
        self.assertContains(r, 'Esperando el primer escaneo')
        self.assertContains(r, 'Ana Uno')
        self.assertContains(r, '0/2 validados')  # Ana Uno y Ana Dos
        self.assertContains(r, 'Validación')  # la pestaña

    def test_trae_el_boton_de_la_camara_y_su_libreria(self):
        r = self.client.get(self.validacion)
        self.assertContains(r, 'Usar la cámara')
        self.assertContains(r, 'data-camara-panel')
        self.assertContains(r, 'id="camara-video"')
        self.assertContains(r, '/static/panel/vendor/html5-qrcode-2.3.8.min.js')
        # La cámara vive fuera de las zonas que se actualizan con cada lectura.
        html = r.content.decode()
        zona = html[html.index('data-region="resultado"'):]
        self.assertNotIn('data-camara-panel', zona[:zona.index('data-region="equipos"')])
        # Los botones de quitar/reabrir solo cambian las zonas: la cámara no se reinicia.
        self.assertNotContains(r, 'data-rapido class="quitar-validacion"')

    def test_la_libreria_de_la_camara_esta_incluida_y_es_la_que_se_reviso(self):
        import hashlib
        from pathlib import Path

        from django.contrib.staticfiles import finders

        archivo = finders.find('panel/vendor/html5-qrcode-2.3.8.min.js')
        self.assertIsNotNone(archivo)
        sha = hashlib.sha256(Path(archivo).read_bytes()).hexdigest()
        readme = Path(finders.find('panel/vendor/README.md')).read_text()
        self.assertIn(sha, readme)  # si cambia el archivo, hay que revisar y actualizar la nota

    def test_el_codigo_de_estudiante_con_prefijo_se_valida_por_sus_numeros(self):
        Jugador.objects.filter(pk=self.a2.pk).update(codigo='N-20231234')
        self.assertContains(self.escanear('20231234'), 'Ana Dos (País 1, n.º 2) validado.')
        Alineacion.objects.filter(jugador=self.a2).update(validado_en=None)
        self.assertContains(self.escanear('N-20231234'), 'Ana Dos (País 1, n.º 2) validado.')
        self.assertContains(self.escanear('N-20231235'), 'no coincide con ningún jugador')

    def test_validar_a_un_jugador(self):
        r = self.escanear('70000001')
        self.assertContains(r, 'data-resultado="success"')
        self.assertContains(r, 'Ana Uno (País 1, n.º 1) validado.')
        self.assertContains(r, '1/2 validados')
        self.assertContains(r, 'Últimos validados')
        self.assertTrue(self.releer().alineacion.get(jugador=self.a1).validado)

    def test_por_codigo_de_estudiante(self):
        self.assertContains(self.escanear('U0002'), 'Ana Dos (País 1, n.º 2) validado.')

    def test_uno_tras_otro_hasta_completar_la_alineacion(self):
        self.escanear('70000001')
        r = self.escanear('U0002')
        self.assertContains(r, 'La alineación de País 1 está completa: lista para jugar.')
        self.assertContains(r, 'Alineación validada')
        self.assertTrue(VerificacionAlineacion.objects.filter(equipo=self.a).exists())
        self.assertNotContains(r, 'Las dos alineaciones están validadas')
        r = self.escanear('70000011')
        self.assertContains(r, 'Las dos alineaciones están validadas')
        self.assertContains(self.client.get(self.url), 'Iniciar partido')  # ya inicia directo

    def test_leer_otra_vez_no_falla(self):
        self.escanear('70000001')
        self.assertContains(self.escanear('70000001'), 'ya estaba validado')

    def test_un_jugador_fuera_de_la_alineacion_no_ingresa(self):
        r = self.escanear('70000012')
        self.assertContains(r, 'data-resultado="error"')
        self.assertContains(r, 'Beto Dos (País 2) es del plantel, pero no está en la alineación enviada')
        self.assertContains(r, 'capitán debe ajustar')
        self.assertFalse(Alineacion.objects.filter(partido=self.propio, jugador=self.b2).exists())

    def test_un_codigo_desconocido_o_vacio(self):
        self.assertContains(self.escanear('55555555'), 'no coincide con ningún jugador')
        self.assertContains(self.escanear('   '), 'Escanea o escribe')
        self.assertFalse(Alineacion.objects.filter(validado_en__isnull=False).exists())

    def test_los_sin_dni_ni_codigo_se_marcan(self):
        Jugador.objects.filter(pk=self.a2.pk).update(codigo=None)
        r = self.client.get(self.validacion)
        self.assertContains(r, 'Sin DNI ni código')
        self.assertContains(r, '1 sin DNI ni código')

    def test_quitar_la_validacion_de_un_jugador(self):
        self.escanear('70000001')
        r = self.client.post(self.accion, {'accion': 'quitar_validacion', 'jugador': self.a1.id, 'next': self.validacion}, follow=True)
        self.assertContains(r, 'Se quitó la validación de Ana Uno')
        self.assertFalse(self.releer().alineacion.get(jugador=self.a1).validado)

    def test_no_se_quita_la_validacion_a_un_jugador_de_otro_partido(self):
        ajeno = Jugador.objects.create(equipo=self.c, nombre='Ajeno', dorsal=1)
        r = self.client.post(self.accion, {'accion': 'quitar_validacion', 'jugador': ajeno.id})
        self.assertEqual(r.status_code, 404)

    def test_reabrir_la_alineacion(self):
        self.escanear('70000001')
        self.escanear('U0002')
        r = self.client.post(self.accion, {'accion': 'quitar_verificacion', 'lado': 'A', 'next': self.validacion}, follow=True)
        self.assertContains(r, 'reabierta: hay que volver a escanear')
        self.assertFalse(VerificacionAlineacion.objects.exists())
        self.assertFalse(Alineacion.objects.filter(validado_en__isnull=False).exists())

    def test_el_capitan_ve_quien_esta_validado_y_no_puede_cambiarlo(self):
        self.escanear('70000001')
        self.client.force_login(self.capi)
        url = reverse('panel:capitan_partido', args=[self.propio.pk])
        r = self.client.get(url)
        self.assertContains(r, '✓ Validado')
        self.assertContains(r, '1/2 validados')
        self.assertContains(r, f'<select name="a-j{self.a1.id}" disabled')
        r = self.client.post(url, {f'a-j{self.a1.id}': '', f'a-j{self.a2.id}': 'titular', f'a-j{self.jugador.id}': ''}, follow=True)
        self.assertTrue(self.releer().alineacion.filter(jugador=self.a1).exists())  # no pudo sacarlo

    def test_el_capitan_no_escanea(self):
        self.client.force_login(self.capi)
        self.assertEqual(self.client.post(self.accion, {'accion': 'escanear', 'codigo': '70000001'}).status_code, 403)
        self.assertEqual(self.client.get(self.validacion).status_code, 403)

    def test_el_dni_no_sale_en_pantalla_ni_en_el_api_publico(self):
        self.escanear('70000001')
        html = self.client.get(self.validacion).content.decode()
        self.assertNotIn('70000001', html.replace('value="70000001"', ''))
        publico = self.client.get(reverse('partido-detail', args=[self.propio.pk])).content.decode()
        for secreto in ('70000001', 'U0002', 'dni', 'codigo', 'validado'):
            self.assertNotIn(secreto, publico)

    def test_la_barra_y_la_lista_cuentan_las_alineaciones_validadas(self):
        self.escanear('70000001')
        self.escanear('U0002')
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Alineaciones 1/2 validadas')

    def test_partido_sin_equipos_no_tiene_validacion(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, fecha_hora=timezone.now())
        r = self.client.get(reverse('panel:validacion', args=[p.pk]), follow=True)
        self.assertRedirects(r, reverse('panel:mesa'))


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


class RaizTests(TestCase):
    def test_la_raiz_lleva_al_login_del_panel(self):
        r = self.client.get('/')
        self.assertRedirects(r, reverse('panel:entrar'), fetch_redirect_response=False)
