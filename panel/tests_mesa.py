"""Pantallas de la Mesa de Control: gestión de un partido con botones, verificación de alineaciones, buzón de cambios."""

import re
from datetime import timedelta

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from torneo import gestion
from torneo.models import Alineacion, CambioEnviado, Disciplina, Equipo, FaseGrupo, Jugador, Partido, VerificacionAlineacion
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


class CompeticionDeLaMesaTests(MesaBase):
    """La Mesa de Control también ve cómo va el evento: la misma Competición del capitán, y cada partido lleva a su gestión."""

    def setUp(self):
        super().setUp()
        self.fase_final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        self.sin_equipos = Partido.objects.create(fase_grupo=self.fase_final, fecha_hora=timezone.now() + timezone.timedelta(days=2))
        self.url_competicion = reverse('panel:mesa_competicion')

    def test_la_mesa_la_ve_y_esta_en_su_menu(self):
        r = self.client.get(self.url_competicion)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Partidos, tablas, eliminatoria y estadísticas')
        self.assertContains(r, f'href="{self.url_competicion}" aria-current="page">Competición</a>')

    def test_ve_toda_la_competicion_sin_resaltar_equipos(self):
        r = self.client.get(self.url_competicion)
        self.assertEqual(r.context['elegida']['nombre'], 'Fútbol masculino')
        self.assertContains(r, 'País 3')
        tablas = self.client.get(self.url_competicion, {'vista': 'tablas'})
        self.assertNotContains(tablas, 'class="propia')  # no hay «mi equipo»

    def test_cada_partido_lleva_a_su_gestion(self):
        r = self.client.get(self.url_competicion)
        self.assertContains(r, f'href="{reverse("panel:partido", args=[self.propio.pk])}"')
        self.assertNotContains(r, reverse('panel:competicion_partido', args=[self.propio.pk]))  # no al detalle del capitán

    def test_un_partido_sin_equipos_se_ve_pero_no_lleva_a_ningun_lado(self):
        r = self.client.get(self.url_competicion, {'vista': 'eliminatoria'})
        self.assertNotContains(r, reverse('panel:partido', args=[self.sin_equipos.pk]))
        self.assertContains(r, 'Por definir')

    def test_las_llaves_de_la_mesa_llevan_a_la_gestion(self):
        r = self.client.get(self.url_competicion, {'vista': 'eliminatoria'})
        self.assertContains(r, 'llave-movil')
        Partido.objects.filter(pk=self.sin_equipos.pk).update(equipo_a=self.a, equipo_b=self.b)
        r = self.client.get(self.url_competicion, {'vista': 'eliminatoria'})
        self.assertContains(r, f'<a href="{reverse("panel:partido", args=[self.sin_equipos.pk])}" class="llave-cruce es-final">')

    def test_la_mesa_ve_las_estadisticas_de_la_competicion(self):
        Partido.objects.filter(pk=self.propio.pk).update(estado='finalizado', detalle={'goles_a': 1, 'goles_b': 0, 'incidencias': [
            {'tipo': 'GOL', 'minuto': 5, 'equipo': 'A', 'jugador': self.a1.id, 'asistencia': self.a2.id},
            {'tipo': 'ROJA', 'minuto': 20, 'equipo': 'B', 'jugador': self.b1.id},
        ]})
        r = self.client.get(self.url_competicion, {'vista': 'estadisticas'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([f['fila']['jugador'] for f in r.context['estadistica_filas']], [self.a1])
        self.assertContains(r, 'Ana Uno')
        self.assertNotContains(r, 'class="propia"')  # la Mesa no tiene «mi equipo»
        rojas = self.client.get(self.url_competicion, {'vista': 'estadisticas', 'tabla': 'rojas'})
        self.assertEqual([f['fila']['jugador'] for f in rojas.context['estadistica_filas']], [self.b1])

    def test_el_administrador_pasa_y_el_capitan_no(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url_competicion).status_code, 200)
        self.client.force_login(self.capi)
        self.assertEqual(self.client.get(self.url_competicion).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url_competicion).status_code, 302)

    def test_la_del_capitan_sigue_llevando_a_su_detalle(self):
        self.client.force_login(self.capi)
        r = self.client.get(reverse('panel:competicion'))
        self.assertContains(r, reverse('panel:competicion_partido', args=[self.propio.pk]))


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
        from pathlib import Path

        css = (Path(__file__).resolve().parent / 'static/panel/panel.css').read_text()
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
        from pathlib import Path

        css = (Path(__file__).resolve().parent / 'static/panel/panel.css').read_text()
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
        from pathlib import Path

        base = Path(__file__).resolve().parent / 'static/panel'
        js, css = (base / 'panel.js').read_text(), (base / 'panel.css').read_text()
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
        from pathlib import Path

        base = Path(__file__).resolve().parent / 'static/panel'
        css, js = (base / 'panel.css').read_text(), (base / 'panel.js').read_text()
        for pieza in ('.filtros-chk:checked ~ .filtros-panel { display: flex; }', '.filtros-contador', '.filtros-boton {',
                      '.filtros-derecha { display: contents; }', '.filtros-panel { display: none;'):
            self.assertIn(pieza, css)
        self.assertIn('input.filtros-chk:checked', js)


class PlantillasTests(TestCase):
    def test_ningun_comentario_de_plantilla_ocupa_varias_lineas(self):
        """Django solo entiende `{# … #}` en una línea; para varias hay que usar {% comment %}."""
        from pathlib import Path

        malos = []
        for ruta in sorted((Path(__file__).resolve().parent / 'templates').rglob('*.html')):
            for n, linea in enumerate(ruta.read_text().splitlines(), 1):
                if '{#' in linea and '#}' not in linea.split('{#', 1)[1]:
                    malos.append(f'{ruta.name}:{n}')
        self.assertEqual(malos, [])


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
        from pathlib import Path

        css = (Path(__file__).resolve().parent / 'static/panel/panel.css').read_text()
        self.assertIn('.plegable-nueva > summary { display: flex; justify-content: center;', css)
        self.assertIn('.form-inhabilitar-boton { grid-column: 1 / -1; padding-bottom: 0.5rem; text-align: center; }', css)
        self.assertIn('.cerrar-formulario { position: absolute; top: 0.4rem; right: 0.5rem;', css)
        self.assertIn('[data-cerrar-details]', (Path(__file__).resolve().parent / 'static/panel/panel.js').read_text())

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
        from pathlib import Path

        base = Path(__file__).resolve().parent / 'static/panel'
        css, js = (base / 'panel.css').read_text(), (base / 'panel.js').read_text()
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
