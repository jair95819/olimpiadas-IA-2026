from django.conf import settings
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from torneo.models import Alineacion, Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido


def equipo(disciplina, n, genero='masculino'):
    return Equipo.objects.create(
        disciplina=disciplina,
        genero=genero,
        ciclo=Ciclo.objects.get_or_create(nombre=f'Ciclo {n}', numero_orden=n)[0],
        pais=Pais.objects.get_or_create(nombre=f'País {n}')[0],
    )


SIN_CACHE = {'default': {'BACKEND': 'django.core.cache.backends.dummy.DummyCache'}}
CON_CACHE = {'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}}


@override_settings(CACHES=SIN_CACHE)
class ApiTestCase(TestCase):
    """La API guarda copias unos segundos; estos tests cambian datos y vuelven a pedir, así que corren sin esa caché."""


class ApiLivescoreTests(ApiTestCase):
    @classmethod
    def setUpTestData(cls):
        cls.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        cls.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        cls.fase = FaseGrupo.objects.create(disciplina=cls.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        cls.fase_fem = FaseGrupo.objects.create(disciplina=cls.futbol, genero='femenino', nombre='Grupo A', tipo='grupo')
        cls.a, cls.b = equipo(cls.futbol, 1), equipo(cls.futbol, 2)
        cls.fa, cls.fb = equipo(cls.futbol, 1, 'femenino'), equipo(cls.futbol, 2, 'femenino')
        cls.uno = Jugador.objects.create(equipo=cls.a, nombre='Uno', dorsal=9, dni='12345678', codigo='C-1')
        cls.en_vivo = Partido.objects.create(
            fase_grupo=cls.fase, equipo_a=cls.a, equipo_b=cls.b, fecha_hora=timezone.now(),
            estado='en_vivo', detalle={'goles_a': 1, 'goles_b': 0, 'incidencias': []},
        )
        cls.programado_fem = Partido.objects.create(
            fase_grupo=cls.fase_fem, equipo_a=cls.fa, equipo_b=cls.fb, fecha_hora=timezone.now(),
        )
        cls.walkover = Partido.objects.create(
            fase_grupo=cls.fase, equipo_a=cls.b, equipo_b=cls.a, fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'B', 'notas_arbitro': 'El equipo A no llegó.'},
        )

    def test_publico_sin_login(self):
        r = self.client.get('/api/livescore/partidos/')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.json()), 3)

    def test_detalle_se_entrega_tal_cual(self):
        datos = self.client.get('/api/livescore/partidos/?estado=en_vivo').json()
        self.assertEqual([p['id'] for p in datos], [self.en_vivo.id])
        self.assertEqual(datos[0]['detalle'], {'goles_a': 1, 'goles_b': 0, 'incidencias': []})
        self.assertEqual(datos[0]['equipo_a']['pais']['nombre'], 'País 1')

    def test_partido_trae_su_sede(self):
        self.en_vivo.sede = 'Cancha principal'
        self.en_vivo.save()
        self.assertEqual(self.client.get(f'/api/livescore/partidos/{self.en_vivo.id}/').json()['sede'], 'Cancha principal')
        self.assertEqual(self.client.get(f'/api/livescore/partidos/{self.programado_fem.id}/').json()['sede'], '')
        self.assertTrue(all('sede' in p for p in self.client.get('/api/livescore/partidos/').json()))

    def test_partido_con_equipos_por_definir_se_entrega_con_null(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, equipo_a=None, equipo_b=self.a, fecha_hora=timezone.now(), sede='Coliseo')
        lista = {x['id']: x for x in self.client.get('/api/livescore/partidos/?estado=programado').json()}
        self.assertIsNone(lista[p.id]['equipo_a'])
        self.assertEqual(lista[p.id]['equipo_b']['id'], self.a.id)
        d = self.client.get(f'/api/livescore/partidos/{p.id}/').json()
        self.assertEqual((d['equipo_a'], d['sede'], d['estado']), (None, 'Coliseo', 'programado'))
        self.assertEqual(d['alineacion'], {'A': {'titulares': [], 'suplentes': []}, 'B': {'titulares': [], 'suplentes': []}})
        self.assertEqual(d['detalle'], {'goles_a': 0, 'goles_b': 0, 'incidencias': []})

    def test_partido_programado_trae_plantilla(self):
        d = self.client.get(f'/api/livescore/partidos/{self.programado_fem.id}/').json()
        self.assertEqual(d['detalle'], {'goles_a': 0, 'goles_b': 0, 'incidencias': []})

    def test_walkover_entrega_ganador_y_detalle(self):
        d = self.client.get(f'/api/livescore/partidos/{self.walkover.id}/').json()
        self.assertEqual(d['detalle']['walkover'], 'B')
        # gana el lado B por walkover (equipo_b = cls.a)
        self.assertEqual(d['ganador'], self.a.id)

    def test_partido_trae_su_alineacion_ordenada_por_equipo(self):
        reserva = Jugador.objects.create(equipo=self.a, nombre='Reserva', dorsal=12)
        titular_b = Jugador.objects.create(equipo=self.b, nombre='Titular B', dorsal=1)
        ajeno = Jugador.objects.create(equipo=self.fa, nombre='Otra categoría', dorsal=3)
        for jugador, titular in ((reserva, False), (self.uno, True), (titular_b, True)):
            Alineacion.objects.create(partido=self.en_vivo, jugador=jugador, titular=titular)
        Alineacion.objects.bulk_create([Alineacion(partido=self.en_vivo, jugador=ajeno)])  # no es de ninguno de los dos equipos
        d = self.client.get(f'/api/livescore/partidos/{self.en_vivo.id}/').json()['alineacion']
        self.assertEqual(d['A']['titulares'], [{'id': self.uno.id, 'nombre': 'Uno', 'dorsal': 9}])
        self.assertEqual([j['nombre'] for j in d['A']['suplentes']], ['Reserva'])
        self.assertEqual([j['nombre'] for j in d['B']['titulares']], ['Titular B'])
        self.assertEqual(d['B']['suplentes'], [])
        self.assertNotIn('dni', str(d))
        self.assertNotIn('codigo', str(d))

    def test_partido_sin_alineacion_la_trae_vacia(self):
        d = self.client.get(f'/api/livescore/partidos/{self.programado_fem.id}/').json()['alineacion']
        self.assertEqual(d, {'A': {'titulares': [], 'suplentes': []}, 'B': {'titulares': [], 'suplentes': []}})

    def test_voley_trae_alineacion_e_incidencias_con_cambio(self):
        fase = FaseGrupo.objects.create(disciplina=self.voley, genero='mixto', nombre='Grupo A', tipo='grupo')
        va, vb = equipo(self.voley, 5, 'mixto'), equipo(self.voley, 6, 'mixto')
        sale = Jugador.objects.create(equipo=va, nombre='Sale', dorsal=4)
        entra = Jugador.objects.create(equipo=va, nombre='Entra', dorsal=9)
        p = Partido.objects.create(fase_grupo=fase, equipo_a=va, equipo_b=vb, fecha_hora=timezone.now(), estado='en_vivo')
        Alineacion.objects.create(partido=p, jugador=sale)
        Alineacion.objects.create(partido=p, jugador=entra, titular=False)
        cambio = {'equipo': 'A', 'tipo': 'CAMBIO', 'set': 1, 'puntos_a': 9, 'puntos_b': 4, 'jugador': sale.id, 'entra': entra.id}
        p.detalle = {**p.detalle, 'incidencias': [cambio]}
        p.save()
        d = self.client.get(f'/api/livescore/partidos/{p.id}/').json()
        self.assertEqual(d['detalle']['incidencias'], [cambio])
        self.assertEqual([j['nombre'] for j in d['alineacion']['A']['titulares']], ['Sale'])
        self.assertEqual([j['nombre'] for j in d['alineacion']['A']['suplentes']], ['Entra'])

    def test_la_lista_de_partidos_no_trae_alineacion(self):
        self.assertTrue(all('alineacion' not in p for p in self.client.get('/api/livescore/partidos/').json()))

    def test_partido_trae_deporte_de_la_fase(self):
        d = self.client.get(f'/api/livescore/partidos/{self.en_vivo.id}/').json()
        self.assertEqual(d['fase_grupo']['deporte'], 'futbol')

    def test_filtra_por_genero(self):
        ids = [p['id'] for p in self.client.get('/api/livescore/partidos/?genero=femenino').json()]
        self.assertEqual(ids, [self.programado_fem.id])
        fases = self.client.get(f'/api/livescore/fases/?genero=femenino').json()
        self.assertEqual([f['id'] for f in fases], [self.fase_fem.id])
        equipos = self.client.get('/api/livescore/equipos/?genero=femenino').json()
        self.assertEqual({e['genero'] for e in equipos}, {'femenino'})

    def test_filtra_por_disciplina(self):
        self.assertEqual(self.client.get(f'/api/livescore/partidos/?disciplina={self.voley.id}').json(), [])

    def test_equipo_detalle_incluye_jugadores_sin_datos_personales(self):
        j = self.client.get(f'/api/livescore/equipos/{self.a.id}/').json()['jugadores'][0]
        self.assertEqual(j['dorsal'], 9)
        self.assertEqual(set(j), {'id', 'nombre', 'dorsal', 'partidos', 'goles', 'asistencias'})  # nada de dni ni codigo
        self.assertEqual((j['partidos'], j['goles'], j['asistencias']), (0, 0, 0))  # aún sin partidos con alineación

    def test_solo_lectura(self):
        for metodo in ('post', 'put', 'patch', 'delete'):
            r = getattr(self.client, metodo)(f'/api/livescore/partidos/{self.en_vivo.id}/')
            self.assertEqual(r.status_code, 405, metodo)

    def test_permiso_por_defecto_es_solo_staff(self):
        from rest_framework.settings import api_settings
        self.assertEqual([p.__name__ for p in api_settings.DEFAULT_PERMISSION_CLASSES], ['IsAdminUser'])

    def test_cors_solo_origen_del_frontend(self):
        r = self.client.get('/api/livescore/partidos/', headers={'origin': 'http://localhost:3000'})
        self.assertEqual(r.headers.get('access-control-allow-origin'), 'http://localhost:3000')
        r = self.client.get('/api/livescore/partidos/', headers={'origin': 'http://malo.example'})
        self.assertNotIn('access-control-allow-origin', r.headers)


class ApiPosicionesTests(ApiTestCase):
    def test_tabla_de_grupo_publica_y_eliminatoria_sin_tabla(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        grupo = FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        final = FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        a, b = equipo(futbol, 1), equipo(futbol, 2)
        Partido.objects.create(
            fase_grupo=grupo, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), estado='finalizado',
            detalle={'goles_a': 2, 'goles_b': 0, 'incidencias': []},
        )
        r = self.client.get(f'/api/livescore/fases/{grupo.id}/posiciones/')
        self.assertEqual(r.status_code, 200)
        filas = r.json()
        self.assertEqual([f['posicion'] for f in filas], [1, 2])
        self.assertEqual(filas[0]['equipo']['pais']['nombre'], 'País 1')
        self.assertEqual((filas[0]['pts'], filas[0]['dg'], filas[1]['pts']), (3, 2, 0))
        self.assertEqual(self.client.get(f'/api/livescore/fases/{final.id}/posiciones/').status_code, 404)


class ApiEstadisticasTests(ApiTestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b = equipo(self.futbol, 1), equipo(self.futbol, 2)
        self.ana = Jugador.objects.create(equipo=self.a, nombre='Ana', dorsal=9, dni='12345678', codigo='C-9')
        self.beto = Jugador.objects.create(equipo=self.a, nombre='Beto', dorsal=10)
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        for j in (self.ana, self.beto):
            Alineacion.objects.create(partido=p, jugador=j)
        p.detalle = {'goles_a': 2, 'goles_b': 0, 'incidencias': [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.ana.id, 'asistencia': self.beto.id},
            {'equipo': 'A', 'tipo': 'PENAL', 'minuto': 9, 'jugador': self.ana.id},
            {'equipo': 'A', 'tipo': 'AMARILLA', 'minuto': 20, 'jugador': self.beto.id},
        ]}
        p.save()

    def test_publico_y_con_las_cuatro_tablas(self):
        r = self.client.get('/api/livescore/estadisticas/')
        self.assertEqual(r.status_code, 200)
        d = r.json()
        self.assertEqual(set(d), {'goles', 'asistencias', 'amarillas', 'rojas'})
        self.assertEqual([(f['jugador']['nombre'], f['total'], f['posicion']) for f in d['goles']], [('Ana', 2, 1)])
        self.assertEqual([(f['jugador']['nombre'], f['total']) for f in d['asistencias']], [('Beto', 1)])
        self.assertEqual([f['jugador']['nombre'] for f in d['amarillas']], ['Beto'])
        self.assertEqual(d['rojas'], [])
        self.assertEqual(d['goles'][0]['equipo']['pais']['nombre'], 'País 1')

    def test_nunca_expone_dni_ni_codigo(self):
        fila = self.client.get('/api/livescore/estadisticas/').json()['goles'][0]
        self.assertEqual(set(fila['jugador']), {'id', 'nombre', 'dorsal'})
        self.assertNotIn('12345678', str(fila))

    def test_filtra_por_categoria(self):
        con = self.client.get(f'/api/livescore/estadisticas/?disciplina={self.futbol.id}&genero=masculino').json()
        self.assertEqual(len(con['goles']), 1)
        sin = self.client.get(f'/api/livescore/estadisticas/?disciplina={self.futbol.id}&genero=femenino').json()
        self.assertEqual(sin, {'goles': [], 'asistencias': [], 'amarillas': [], 'rojas': []})

    def test_disciplina_invalida_es_404_y_solo_lectura(self):
        self.assertEqual(self.client.get('/api/livescore/estadisticas/?disciplina=abc').status_code, 404)
        self.assertEqual(self.client.post('/api/livescore/estadisticas/').status_code, 405)



class ApiBanderasTests(ApiTestCase):
    def test_el_pais_trae_el_archivo_de_su_bandera_y_ningun_enlace_externo(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        e = equipo(futbol, 1)
        e.pais.bandera = 'banderas/portugal.webp'
        e.pais.save()
        pais = self.client.get('/api/livescore/equipos/').json()[0]['pais']
        self.assertEqual(pais['bandera'], 'banderas/portugal.webp')
        self.assertNotIn('bandera_url', pais)


@override_settings(CACHES=CON_CACHE)
class ApiCacheTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)

    def test_la_segunda_peticion_sale_de_la_copia(self):
        Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.assertEqual(len(self.client.get('/api/livescore/disciplinas/').json()), 1)
        Disciplina.objects.create(nombre='Vóley', tipo='voley')
        self.assertEqual(len(self.client.get('/api/livescore/disciplinas/').json()), 1)
        cache.clear()
        self.assertEqual(len(self.client.get('/api/livescore/disciplinas/').json()), 2)

    def test_cada_direccion_con_sus_filtros_tiene_su_copia(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        FaseGrupo.objects.create(disciplina=futbol, genero='femenino', nombre='Final', tipo='eliminatoria')
        self.assertEqual(len(self.client.get('/api/livescore/fases/?genero=masculino').json()), 1)
        self.assertEqual(len(self.client.get('/api/livescore/fases/?genero=femenino').json()), 1)
        self.assertEqual(len(self.client.get('/api/livescore/fases/').json()), 2)

    def test_los_errores_no_se_guardan(self):
        self.assertEqual(self.client.get('/api/livescore/fases/999/posiciones/').status_code, 404)
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        fase = FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.assertEqual(self.client.get(f'/api/livescore/fases/{fase.id}/posiciones/').status_code, 200)

    def test_la_estadistica_tambien_se_guarda(self):
        r = self.client.get('/api/livescore/estadisticas/')
        self.assertEqual(r.status_code, 200)
        self.assertIn(f'max-age={settings.API_CACHE_SEGUNDOS}', r['Cache-Control'])
