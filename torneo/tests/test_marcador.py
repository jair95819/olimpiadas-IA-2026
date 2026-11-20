"""Los formularios de marcador por deporte (`torneo/marcador.py`) y su pantalla en el admin."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .. import detalle as dj
from ..models import Disciplina, Equipo, FaseGrupo, Partido
from .base import crear_equipo


class MarcadorAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', password='x'))
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')

    def nuevo(self, disciplina, **kw):
        fase = FaseGrupo.objects.create(disciplina=disciplina, genero='masculino', nombre='Grupo A', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(disciplina, 1), equipo_b=crear_equipo(disciplina, 2),
            fecha_hora=timezone.now(), **kw,
        )
        return p, reverse('panel:marcador', args=[p.pk])

    def datos(self, estado='en_vivo', cabecera=None, filas=(), incidencias=(), **general):
        d = {'g-estado': estado, 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': '', **general}
        d.update({f'd-{k}': v for k, v in (cabecera or {}).items()})
        d.update({'f-TOTAL_FORMS': len(filas), 'f-INITIAL_FORMS': 0, 'f-MIN_NUM_FORMS': 0, 'f-MAX_NUM_FORMS': 1000})
        for i, fila in enumerate(filas):
            d.update({f'f-{i}-{k}': v for k, v in fila.items()})
        # vóley: segunda lista (incidencias), vacía salvo que se pase `incidencias`
        d.update({'i-TOTAL_FORMS': len(incidencias), 'i-INITIAL_FORMS': 0, 'i-MIN_NUM_FORMS': 0, 'i-MAX_NUM_FORMS': 1000})
        for i, fila in enumerate(incidencias):
            d.update({f'i-{i}-{k}': v for k, v in fila.items()})
        return d

    def test_pantalla_carga_para_cada_deporte(self):
        for disciplina in (self.futbol, self.voley):
            _, url = self.nuevo(disciplina)
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, disciplina)
            Partido.objects.all().delete()
            FaseGrupo.objects.all().delete()
            Equipo.objects.all().delete()

    def test_requiere_sesion(self):
        _, url = self.nuevo(self.futbol)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_futbol_guarda_detalle_y_ordena_incidencias(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 2, 'goles_b': 1},
            filas=[
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 29, 'jugador': ''},
                {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 12, 'jugador': ''},
            ],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['goles_a'], 2)
        self.assertEqual([i['minuto'] for i in p.detalle['incidencias']], [12, 29])
        self.assertNotIn('jugador', p.detalle['incidencias'][0])  # sin jugador no se guarda la clave

    def test_futbol_guarda_el_adicional_y_ordena_despues_del_minuto_15(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 2, 'goles_b': 0},
            filas=[
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15, 'adicional': 2, 'jugador': ''},
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15, 'adicional': '', 'jugador': ''},
            ],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15},
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15, 'adicional': 2},
        ])

    def test_el_adicional_solo_pasado_el_15_o_el_30(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 1, 'goles_b': 0}, filas=[{'equipo': 'A', 'tipo': 'GOL', 'minuto': 10, 'adicional': 2, 'jugador': ''}],
        ))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'tiempo adicional')
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [])

    def test_guardar_la_edicion_completa_conserva_el_reloj(self):
        from .. import reloj

        inicio = timezone.now() - timedelta(minutes=5)
        p, url = self.nuevo(self.futbol, estado='en_vivo', detalle={**dj.plantilla('futbol'), 'reloj': reloj.nuevo(inicio)})
        r = self.client.post(url, self.datos('en_vivo', {'goles_a': 1, 'goles_b': 0}))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['reloj'], reloj.nuevo(inicio))  # tal cual: el reloj no se edita aquí

    def test_el_estado_elegido_a_mano_ajusta_el_reloj(self):
        from .. import reloj

        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('en_vivo', {'goles_a': 0, 'goles_b': 0}))
        p.refresh_from_db()
        self.assertEqual(reloj.periodo(p.detalle['reloj']), 'primer_tiempo')  # en vivo sin reloj: empieza a correr
        self.client.post(url, self.datos('finalizado', {'goles_a': 1, 'goles_b': 0}))
        p.refresh_from_db()
        self.assertEqual(reloj.periodo(p.detalle['reloj']), 'terminado')
        self.client.post(url, self.datos('programado', {'goles_a': 0, 'goles_b': 0}))
        p.refresh_from_db()
        self.assertNotIn('reloj', p.detalle)

    def test_finalizar_completa_ganador(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('finalizado', {'goles_a': 0, 'goles_b': 3}))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_b)

    def test_empate_con_desempate_explicito(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('finalizado', {'goles_a': 1, 'goles_b': 1}, **{'g-desempate': 'A'}))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_a)

    def test_resultado_cambia_y_ganador_se_recalcula(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('finalizado', {'goles_a': 2, 'goles_b': 0}))
        self.client.post(url, self.datos('finalizado', {'goles_a': 0, 'goles_b': 2}))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_b)

    def test_walkover(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos('finalizado', **{'g-walkover': 'B', 'g-notas_arbitro': 'A no llegó.'}))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle, {'walkover': 'B', 'notas_arbitro': 'A no llegó.'})
        self.assertEqual(p.ganador, p.equipo_b)

    def test_walkover_en_partido_no_finalizado_muestra_error(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos('en_vivo', **{'g-walkover': 'A'}))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'walkover solo se registra')

    def test_voley_set_imposible_muestra_error_sin_guardar(self):
        p, url = self.nuevo(self.voley)  # fase de grupo: sets a 20
        r = self.client.post(url, self.datos(filas=[{'set': 1, 'puntos_a': 25, 'puntos_b': 10}]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'no es posible')
        p.refresh_from_db()
        self.assertEqual(p.detalle['parciales'], [])

    def test_voley_calcula_sets_desde_parciales_y_set_en_juego_no_cuenta(self):
        p, url = self.nuevo(self.voley)
        r = self.client.post(url, self.datos(
            filas=[{'set': 2, 'puntos_a': 7, 'puntos_b': 9}, {'set': 1, 'puntos_a': 20, 'puntos_b': 10}],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual([x['set'] for x in p.detalle['parciales']], [1, 2])
        self.assertEqual((p.detalle['sets_a'], p.detalle['sets_b'], p.detalle['set_actual']), (1, 0, 2))

    def test_voley_finalizado_gana_con_dos_sets(self):
        p, url = self.nuevo(self.voley)
        self.client.post(url, self.datos('finalizado', filas=[
            {'set': 1, 'puntos_a': 18, 'puntos_b': 20}, {'set': 2, 'puntos_a': 17, 'puntos_b': 20},
        ]))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_b)
        self.assertEqual((p.detalle['sets_b'], p.detalle['set_actual']), (2, 2))

    def test_voley_no_finaliza_sin_ganador(self):
        p, url = self.nuevo(self.voley)
        r = self.client.post(url, self.datos('finalizado', filas=[{'set': 1, 'puntos_a': 20, 'puntos_b': 10}]))
        self.assertContains(r, 'no termina hasta que un equipo gane 2 sets')

    def test_filas_vacias_tal_como_las_envia_el_navegador_se_ignoran(self):
        p, url = self.nuevo(self.futbol)
        html = self.client.get(url).content.decode()
        # lo que un navegador enviaría por defecto: la primera opción de cada select
        for campo in ('equipo', 'tipo'):
            select = html[html.index(f'name="f-0-{campo}"'):]
            self.assertIn('value=""', select[:select.index('</select>')].split('<option')[1])
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 1, 'goles_b': 0},
            filas=[{'equipo': '', 'tipo': '', 'minuto': '', 'jugador': ''}] * 2,
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [])

    def test_la_pantalla_muestra_valores_guardados(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos(cabecera={'goles_a': 4, 'goles_b': 2},
                                         filas=[{'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': ''}]))
        self.assertContains(self.client.get(url), 'name="f-0-minuto" value="5"')

    def test_partido_sin_equipos_no_abre_marcador_ni_alineacion(self):
        fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=fase, equipo_a=None, equipo_b=None, fecha_hora=timezone.now(), sede='Cancha principal')
        ficha = reverse('admin:torneo_partido_change', args=[p.pk])
        pagina = self.client.get(ficha)
        self.assertEqual(pagina.status_code, 200)
        self.assertContains(pagina, 'define los dos equipos primero')
        self.assertContains(pagina, 'Cancha principal')
        for nombre in ('panel:marcador', 'panel:alineacion'):
            r = self.client.get(reverse(nombre, args=[p.pk]), follow=True)
            self.assertRedirects(r, reverse('panel:mesa'))
            self.assertContains(r, 'Define los dos equipos del partido')
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_changelist')).status_code, 200)

    def test_ficha_del_partido_en_admin_carga(self):
        p, _ = self.nuevo(self.futbol)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_change', args=[p.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_add')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_changelist')).status_code, 200)
