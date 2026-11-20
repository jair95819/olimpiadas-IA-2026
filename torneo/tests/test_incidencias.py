"""Las incidencias de `detalle`: jugadores, asistencias, cambios y la pantalla que las edita."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .. import detalle as dj
from ..models import Alineacion, Disciplina, FaseGrupo, Jugador, Partido
from .base import crear_equipo


class IncidenciasAdminTests(TestCase):
    """Cambios en fútbol e incidencias de vóley desde la pantalla de marcador."""

    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', password='x'))
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')

    def partido(self, disciplina, genero):
        fase = FaseGrupo.objects.create(disciplina=disciplina, genero=genero, nombre='Grupo A', tipo='grupo')
        a, b = crear_equipo(disciplina, 1, genero), crear_equipo(disciplina, 2, genero)
        jugadores = {n: Jugador.objects.create(equipo=e, nombre=nombre, dorsal=d)
                     for n, e, nombre, d in (('a1', a, 'Uno', 1), ('a2', a, 'Dos', 7), ('b1', b, 'Tres', 1))}
        p = Partido.objects.create(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now())
        for n, titular in (('a1', True), ('a2', False), ('b1', True)):
            Alineacion.objects.create(partido=p, jugador=jugadores[n], titular=titular)
        return p, jugadores, reverse('panel:marcador', args=[p.pk])

    def enviar(self, url, listas, estado='en_vivo', **cabecera):
        """listas: {prefijo: [filas]}"""
        datos = {'g-estado': estado, 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': ''}
        datos.update({f'd-{k}': v for k, v in cabecera.items()})
        for prefijo in ('f', 'i'):
            filas = listas.get(prefijo, [])
            datos.update({f'{prefijo}-TOTAL_FORMS': len(filas), f'{prefijo}-INITIAL_FORMS': 0,
                          f'{prefijo}-MIN_NUM_FORMS': 0, f'{prefijo}-MAX_NUM_FORMS': 1000})
            for i, fila in enumerate(filas):
                datos.update({f'{prefijo}-{i}-{k}': v for k, v in fila.items()})
        return self.client.post(url, datos)

    # -- fútbol: cambios
    def test_futbol_guarda_un_cambio_con_los_dos_jugadores(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['a2'].id}]},
                        goles_a=0, goles_b=0)
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [
            {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['a2'].id},
        ])
        html = self.client.get(url).content.decode()  # al volver a abrir la pantalla, el cambio sigue ahí
        self.assertIn(f'<option value="{j["a2"].id}" selected>', html)

    def test_cambio_sin_el_que_entra_da_error_en_la_fila(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': ''}]},
                        goles_a=0, goles_b=0)
        self.assertContains(r, 'Un cambio necesita al que sale')

    def test_solo_un_cambio_lleva_el_que_entra(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['a2'].id}]},
                        goles_a=1, goles_b=0)
        self.assertContains(r, 'Solo un cambio lleva jugador que entra.')

    def test_el_que_entra_debe_ser_del_equipo_de_la_incidencia(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['b1'].id}]},
                        goles_a=0, goles_b=0)
        self.assertContains(r, 'Ese jugador es del otro equipo.')

    # -- fútbol: asistencia en un gol
    def test_futbol_guarda_la_asistencia_de_un_gol(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a2'].id}]},
                        goles_a=1, goles_b=0)
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a2'].id},
        ])
        self.assertIn(f'<option value="{j["a2"].id}" selected>', self.client.get(url).content.decode())

    def test_asistencia_solo_en_un_gol(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'AMARILLA', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a2'].id}]},
                        goles_a=0, goles_b=0)
        self.assertContains(r, 'Solo un gol lleva asistencia.')

    def test_asistencia_pide_al_goleador_y_que_sea_otro_jugador(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        sin_goleador = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': '', 'asistencia': j['a2'].id}]},
                                   goles_a=1, goles_b=0)
        self.assertContains(sin_goleador, 'necesita al goleador')
        mismo = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a1'].id}]},
                            goles_a=1, goles_b=0)
        self.assertContains(mismo, 'deben ser distintos')
        del_otro = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['b1'].id}]},
                               goles_a=1, goles_b=0)
        self.assertContains(del_otro, 'Ese jugador es del otro equipo.')

    def test_solo_el_futbol_ofrece_la_columna_de_asistencia(self):
        columna = '<th>Asistencia (solo en un gol)</th>'
        _, _, url_futbol = self.partido(self.futbol, 'masculino')
        self.assertContains(self.client.get(url_futbol), columna)
        _, _, url_voley = self.partido(self.voley, 'mixto')
        self.assertNotContains(self.client.get(url_voley), columna)
        self.assertNotContains(self.client.get(url_voley), 'Asistencia')

    # -- vóley: parciales e incidencias en dos listas
    def test_voley_guarda_parciales_e_incidencias_ordenadas(self):
        p, j, url = self.partido(self.voley, 'mixto')
        r = self.enviar(url, {
            'f': [{'set': 1, 'puntos_a': 12, 'puntos_b': 10}],
            'i': [
                {'equipo': 'A', 'tipo': 'CAMBIO', 'set': 1, 'puntos_a': 12, 'puntos_b': 10, 'jugador': j['a1'].id, 'entra': j['a2'].id},
                {'equipo': 'B', 'tipo': 'TIEMPO', 'set': 1, 'puntos_a': 8, 'puntos_b': 5, 'jugador': '', 'entra': ''},
            ],
        })
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual([i['tipo'] for i in p.detalle['incidencias']], ['TIEMPO', 'CAMBIO'])  # por set y puntos jugados
        self.assertEqual(p.detalle['incidencias'][1]['entra'], j['a2'].id)
        self.assertEqual(p.detalle['parciales'], [{'set': 1, 'puntos_a': 12, 'puntos_b': 10}])

    def test_voley_ofrece_tipos_y_alineacion(self):
        p, j, url = self.partido(self.voley, 'mixto')
        html = self.client.get(url).content.decode()
        for texto in ('Tiempo muerto', 'Expulsión', 'Descalificación', '>A · 7 Dos</option>', 'name="i-0-set"', 'name="f-0-set"'):
            self.assertIn(texto, html)
        self.assertNotIn('>Gol</option>', html)

    def test_voley_tiempo_con_jugador_rechazado(self):
        p, j, url = self.partido(self.voley, 'mixto')
        r = self.enviar(url, {'i': [{'equipo': 'A', 'tipo': 'TIEMPO', 'set': 1, 'puntos_a': 3, 'puntos_b': 2, 'jugador': j['a1'].id, 'entra': ''}]})
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [])

    def test_guardar_el_marcador_de_voley_no_borra_las_incidencias_que_ya_estaban(self):
        p, j, url = self.partido(self.voley, 'mixto')
        incidencia = {'equipo': 'A', 'tipo': 'AMARILLA', 'set': 1, 'puntos_a': 3, 'puntos_b': 2, 'jugador': j['a1'].id}
        p.detalle = {**dj.plantilla('voley'), 'incidencias': [incidencia]}
        p.save()
        html = self.client.get(url).content.decode()
        self.assertIn('name="i-0-set" value="1"', html)  # llega a la pantalla como fila ya existente
        datos = {'g-estado': 'en_vivo', 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': '',
                 'f-TOTAL_FORMS': 0, 'f-INITIAL_FORMS': 0, 'f-MIN_NUM_FORMS': 0, 'f-MAX_NUM_FORMS': 1000,
                 'i-TOTAL_FORMS': 1, 'i-INITIAL_FORMS': 1, 'i-MIN_NUM_FORMS': 0, 'i-MAX_NUM_FORMS': 1000,
                 'i-0-equipo': 'A', 'i-0-tipo': 'AMARILLA', 'i-0-set': 1, 'i-0-puntos_a': 3, 'i-0-puntos_b': 2,
                 'i-0-jugador': j['a1'].id, 'i-0-entra': ''}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [incidencia])
