"""Estadísticas de jugadores (`torneo/estadisticas.py`) y el resumen del plantel."""

from django.test import TestCase
from django.utils import timezone

from ..models import Alineacion, Disciplina, FaseGrupo, Jugador, Partido
from .base import crear_equipo


class EstadisticasTests(TestCase):
    """Goles, asistencias y tarjetas por jugador, contadas desde las incidencias de los partidos."""

    def setUp(self):
        from ..estadisticas import estadisticas
        self.estadisticas = estadisticas
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b = crear_equipo(self.futbol, 1), crear_equipo(self.futbol, 2)
        self.ana = Jugador.objects.create(equipo=self.a, nombre='Ana', dorsal=9)
        self.beto = Jugador.objects.create(equipo=self.a, nombre='Beto', dorsal=10)
        self.carla = Jugador.objects.create(equipo=self.b, nombre='Carla', dorsal=7)

    def gol(self, lado, jugador, minuto=10, tipo='GOL', **extra):
        return {'equipo': lado, 'tipo': tipo, 'minuto': minuto, 'jugador': jugador.id, **extra}

    def nombres(self, tabla, **filtro):
        return [(f['jugador'].nombre, f['total'], f['posicion']) for f in self.estadisticas(**filtro)[tabla]]

    def alinear(self, partido, *jugadores):
        for j in jugadores:
            Alineacion.objects.create(partido=partido, jugador=j)

    def test_goles_cuentan_gol_y_penal_pero_no_autogol_ni_anonimos(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto, self.carla)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('A', self.ana, 5), self.gol('A', self.ana, 30, 'PENAL'), self.gol('B', self.carla, 20),
            self.gol('A', self.beto, 25, 'AUTOGOL'),  # un autogol no es gol de quien lo comete
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 20},  # anónimo: no suma a nadie
        ]}
        p.save()
        self.assertEqual(self.nombres('goles'), [('Ana', 2, 1), ('Carla', 1, 2)])

    def test_asistencias_solo_de_goles_de_jugada(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('A', self.ana, 5, asistencia=self.beto.id), self.gol('A', self.ana, 9, asistencia=self.beto.id),
            self.gol('A', self.beto, 20, asistencia=self.ana.id),
        ]}
        p.save()
        self.assertEqual(self.nombres('asistencias'), [('Beto', 2, 1), ('Ana', 1, 2)])

    def test_tarjetas_amarillas_y_rojas_por_separado(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto, self.carla)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('A', self.ana, 5, 'AMARILLA'), self.gol('A', self.ana, 25, 'AMARILLA'),
            self.gol('A', self.ana, 26, 'ROJA'), self.gol('B', self.carla, 27, 'AMARILLA'),
        ]}
        p.save()
        self.assertEqual(self.nombres('amarillas'), [('Ana', 2, 1), ('Carla', 1, 2)])
        self.assertEqual(self.nombres('rojas'), [('Ana', 1, 1)])

    def test_empatados_comparten_posicion_y_se_ordenan_por_nombre(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto, self.carla)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('B', self.carla, 1), self.gol('A', self.beto, 2), self.gol('A', self.beto, 3), self.gol('A', self.ana, 4),
            self.gol('B', self.carla, 5),
        ]}
        p.save()
        # Beto y Carla con 2 comparten el 1.º; Ana, con 1, es 3.ª (no 2.ª)
        self.assertEqual(self.nombres('goles'), [('Beto', 2, 1), ('Carla', 2, 1), ('Ana', 1, 3)])

    def test_se_filtra_por_categoria_y_suma_todos_los_partidos_de_ella(self):
        femenino = FaseGrupo.objects.create(disciplina=self.futbol, genero='femenino', nombre='Final', tipo='eliminatoria')
        fa, fb = crear_equipo(self.futbol, 1, 'femenino'), crear_equipo(self.futbol, 2, 'femenino')
        dani = Jugador.objects.create(equipo=fa, nombre='Dani', dorsal=1)
        for fase, equipo_a, equipo_b, jugador, lado in ((self.fase, self.a, self.b, self.ana, 'A'), (self.fase, self.a, self.b, self.ana, 'A'),
                                                       (femenino, fa, fb, dani, 'A')):
            p = Partido.objects.create(fase_grupo=fase, equipo_a=equipo_a, equipo_b=equipo_b, fecha_hora=timezone.now())
            self.alinear(p, jugador)
            p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [self.gol(lado, jugador)]}
            p.save()
        self.assertEqual(self.nombres('goles', disciplina=self.futbol.id, genero='masculino'), [('Ana', 2, 1)])
        self.assertEqual(self.nombres('goles', disciplina=self.futbol.id, genero='femenino'), [('Dani', 1, 1)])
        self.assertEqual({n for n, _, _ in self.nombres('goles')}, {'Ana', 'Dani'})

    def test_walkover_y_partidos_sin_incidencias_no_suman(self):
        Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(),
                               estado='finalizado', detalle={'walkover': 'A'})
        Partido.objects.create(fase_grupo=self.fase, equipo_a=None, equipo_b=None, fecha_hora=timezone.now())
        self.assertEqual(self.estadisticas(), {'goles': [], 'asistencias': [], 'amarillas': [], 'rojas': []})

    def test_trae_al_jugador_con_su_equipo(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [self.gol('A', self.ana)]}
        p.save()
        fila = self.estadisticas()['goles'][0]
        self.assertEqual((fila['jugador'], fila['equipo']), (self.ana, self.a))


class ResumenDePlantelTests(TestCase):
    """Partidos jugados, goles y asistencias de cada jugador de un equipo."""

    def setUp(self):
        from ..estadisticas import resumen_de_plantel
        self.resumen = resumen_de_plantel
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b, self.c = (crear_equipo(self.futbol, n) for n in (1, 2, 3))
        self.titular = Jugador.objects.create(equipo=self.a, nombre='Titular', dorsal=1)
        self.suplente_que_entra = Jugador.objects.create(equipo=self.a, nombre='Entra', dorsal=2)
        self.suplente_que_no = Jugador.objects.create(equipo=self.a, nombre='Banca', dorsal=3)
        self.sin_convocar = Jugador.objects.create(equipo=self.a, nombre='Libre', dorsal=4)
        self.rival = Jugador.objects.create(equipo=self.b, nombre='Rival', dorsal=1)

    def partido(self, estado='finalizado', rival=None, **detalle):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=rival or self.b, fecha_hora=timezone.now())
        for jugador, titular in ((self.titular, True), (self.suplente_que_entra, False), (self.suplente_que_no, False)):
            Alineacion.objects.create(partido=p, jugador=jugador, titular=titular)
        p.estado, p.detalle = estado, {'goles_a': 0, 'goles_b': 0, 'incidencias': [], **detalle}
        p.save()
        return p

    def datos(self, jugador):
        r = self.resumen(self.a)[jugador.id]
        return r['partidos'], r['goles'], r['asistencias']

    def test_titular_y_suplente_que_entra_juegan_el_suplente_que_no_entra_no(self):
        self.partido(incidencias=[{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20,
                                   'jugador': self.titular.id, 'entra': self.suplente_que_entra.id}])
        self.assertEqual(self.datos(self.titular), (1, 0, 0))
        self.assertEqual(self.datos(self.suplente_que_entra), (1, 0, 0))
        self.assertEqual(self.datos(self.suplente_que_no), (0, 0, 0))
        self.assertEqual(self.datos(self.sin_convocar), (0, 0, 0))

    def test_goles_y_asistencias_se_suman_por_partido(self):
        gol = {'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.titular.id, 'asistencia': self.suplente_que_entra.id}
        self.partido(incidencias=[gol, {**gol, 'minuto': 9}, {'equipo': 'A', 'tipo': 'PENAL', 'minuto': 20, 'jugador': self.titular.id}])
        self.partido(incidencias=[{**gol, 'minuto': 3, 'asistencia': self.suplente_que_no.id}])
        self.assertEqual(self.datos(self.titular), (2, 4, 0))  # 2 goles y 1 penal en el primero, 1 gol en el segundo
        self.assertEqual(self.datos(self.suplente_que_entra), (0, 0, 2))  # asistió pero no entró: no jugó
        self.assertEqual(self.datos(self.suplente_que_no), (0, 0, 1))

    def test_un_partido_en_vivo_cuenta_y_uno_programado_no(self):
        self.partido(estado='en_vivo')
        self.partido(estado='programado')
        self.assertEqual(self.datos(self.titular), (1, 0, 0))

    def test_un_walkover_no_cuenta_para_nadie(self):
        p = self.partido()
        p.detalle = {'walkover': 'A'}
        p.save()
        self.assertEqual(self.datos(self.titular), (0, 0, 0))

    def test_cuenta_como_local_y_como_visita_y_no_mezcla_equipos(self):
        self.partido()
        otro = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.c, equipo_b=self.a, fecha_hora=timezone.now())
        Alineacion.objects.create(partido=otro, jugador=self.titular)
        otro.estado = 'en_vivo'
        otro.save()
        self.assertEqual(self.datos(self.titular), (2, 0, 0))
        self.assertNotIn(self.rival.id, self.resumen(self.a))  # solo los jugadores de ese equipo
        self.assertEqual(self.resumen(self.b)[self.rival.id]['partidos'], 0)  # no tiene alineación registrada
