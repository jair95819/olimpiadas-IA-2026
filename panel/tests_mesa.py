"""Pantallas de la Mesa de Control: gestión de un partido con botones, verificación de alineaciones, buzón de cambios."""

from django.contrib.auth.models import Group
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
        r = self.hacer('incidencia', lado='A', tipo='GOL', jugador=self.a1.id, asistencia=self.a2.id, minuto=12)
        self.assertContains(r, 'Registrado: gol.')
        self.assertContains(r, 'Asistencia: Ana Dos')
        self.assertEqual(self.releer().detalle['goles_a'], 1)
        api = self.client.get(reverse('partido-detail', args=[self.propio.pk])).json()  # lo que consume el Livescore
        self.assertEqual(api['detalle']['goles_a'], 1)
        self.assertEqual(api['detalle']['incidencias'][0]['jugador'], self.a1.id)

    def test_un_error_avisa_y_no_guarda(self):
        self.hacer('iniciar')
        r = self.hacer('incidencia', lado='A', tipo='GOL', jugador=self.b1.id, minuto=5)  # jugador del rival
        self.assertContains(r, 'class="error"')
        self.assertEqual(self.releer().detalle['goles_a'], 0)
        r = self.hacer('incidencia', lado='A', tipo='GOL')  # sin minuto
        self.assertContains(r, 'Indica el minuto')

    def test_sin_iniciar_no_se_anota(self):
        r = self.hacer('incidencia', lado='A', tipo='GOL', minuto=5)
        self.assertContains(r, 'inícialo primero')

    def test_quitar_una_incidencia_desde_la_lista(self):
        self.hacer('iniciar')
        self.hacer('incidencia', lado='A', tipo='GOL', minuto=5)
        r = self.client.get(self.url)
        self.assertContains(r, 'name="accion" value="quitar"')
        token = self.releer().detalle['incidencias'][0]
        from torneo.gestion import token_de

        r = self.hacer('quitar', token=token_de(token, 0))
        self.assertContains(r, 'Incidencia quitada.')
        d = self.releer().detalle
        self.assertEqual((d['goles_a'], d['incidencias']), (0, []))

    def test_finalizar_y_reabrir(self):
        self.hacer('iniciar')
        self.hacer('incidencia', lado='B', tipo='GOL', minuto=9)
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

    def test_acciones_raras(self):
        self.assertContains(self.hacer('volar'), 'Acción desconocida')
        self.hacer('iniciar')
        self.assertContains(self.hacer('incidencia', lado='A', tipo='GOL', minuto='abc'), 'no es válido')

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
        self.assertContains(self.client.get(self.url), 'alineación validada')
        self.assertContains(self.client.get(self.url), 'alineación sin validar')
        self.assertContains(self.client.get(reverse('panel:mesa')), 'Alineaciones 1/2 validadas')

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
            self.accion, {'accion': 'cambio_registrar', 'cambio': self.cambio.id, 'minuto': 70, 'next': reverse('panel:cambios')}, follow=True,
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
        r = self.hacer('cambio_registrar', cambio=self.cambio.id, minuto=10)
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

    def test_la_lista_filtra_por_categoria_y_muestra_los_en_vivo_siempre(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        r = self.client.get(reverse('panel:mesa'))  # la primera categoría
        self.assertContains(r, 'Fútbol masculino')
        self.assertContains(r, 'Vóley mixto')
        self.assertContains(r, 'En vivo')  # el de vóley aparece arriba aunque se esté viendo fútbol
        r = self.client.get(reverse('panel:mesa'), {'disciplina': voley.id, 'genero': 'mixto'})
        self.assertContains(r, 'Todos')

    def test_sin_elegir_se_abre_la_categoria_que_esta_jugando(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(voley, 7, 'mixto'), equipo_b=crear_equipo(voley, 8, 'mixto'),
            fecha_hora=timezone.now(), estado='en_vivo',
        )
        r = self.client.get(reverse('panel:mesa'))
        self.assertEqual(r.context['elegida']['nombre'], 'Vóley mixto')  # aunque Fútbol viene antes en la lista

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
