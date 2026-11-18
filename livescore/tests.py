from django.test import TestCase
from django.utils import timezone

from torneo.models import Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido


def equipo(disciplina, n, genero='masculino'):
    return Equipo.objects.create(
        disciplina=disciplina,
        genero=genero,
        ciclo=Ciclo.objects.get_or_create(nombre=f'Ciclo {n}', numero_orden=n)[0],
        pais=Pais.objects.get_or_create(nombre=f'País {n}')[0],
    )


class ApiLivescoreTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        cls.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        cls.fase = FaseGrupo.objects.create(disciplina=cls.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        cls.fase_fem = FaseGrupo.objects.create(disciplina=cls.futbol, genero='femenino', nombre='Grupo A', tipo='grupo')
        cls.a, cls.b = equipo(cls.futbol, 1), equipo(cls.futbol, 2)
        cls.fa, cls.fb = equipo(cls.futbol, 1, 'femenino'), equipo(cls.futbol, 2, 'femenino')
        Jugador.objects.create(equipo=cls.a, nombre='Uno', dorsal=9, dni='12345678', codigo='C-1')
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

    def test_partido_programado_trae_plantilla(self):
        d = self.client.get(f'/api/livescore/partidos/{self.programado_fem.id}/').json()
        self.assertEqual(d['detalle'], {'goles_a': 0, 'goles_b': 0, 'incidencias': []})

    def test_walkover_entrega_ganador_y_detalle(self):
        d = self.client.get(f'/api/livescore/partidos/{self.walkover.id}/').json()
        self.assertEqual(d['detalle']['walkover'], 'B')
        # gana el lado B por walkover (equipo_b = cls.a)
        self.assertEqual(d['ganador'], self.a.id)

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
        self.assertEqual(set(j), {'id', 'nombre', 'dorsal'})  # nada de dni ni codigo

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


class ApiPosicionesTests(TestCase):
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
