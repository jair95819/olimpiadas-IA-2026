"""Las tablas de posiciones (`torneo/posiciones.py`): puntos, desempates y fases sin tabla."""

from django.test import TestCase
from django.utils import timezone

from ..models import Disciplina, FaseGrupo, Partido
from .base import crear_equipo


class PosicionesTests(TestCase):
    def setUp(self):
        from ..posiciones import posiciones
        self.posiciones = posiciones
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.eq = {letra: crear_equipo(self.futbol, i) for i, letra in enumerate('ABCD', start=1)}
        self.letra = {e.id: letra for letra, e in self.eq.items()}

    def jugar(self, x, y, gx, gy, estado='finalizado'):
        d = {'goles_a': gx, 'goles_b': gy, 'incidencias': []}
        return Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.eq[x], equipo_b=self.eq[y],
            fecha_hora=timezone.now(), estado=estado, detalle=d,
        )

    def filas(self):
        return {self.letra[f['equipo'].id]: f for f in self.posiciones(self.fase)}

    def orden(self):
        return [self.letra[f['equipo'].id] for f in self.posiciones(self.fase)]

    def test_partido_sin_equipos_no_cuenta_ni_rompe_la_tabla(self):
        self.jugar('A', 'B', 2, 0)
        Partido.objects.create(fase_grupo=self.fase, equipo_a=None, equipo_b=self.eq['C'], fecha_hora=timezone.now())
        self.assertEqual(sorted(self.filas()), ['A', 'B'])  # C aún no aparece: su único partido tiene un equipo por definir

    def test_puntos_3_1_0_y_orden(self):
        self.jugar('A', 'B', 2, 0)   # A gana
        self.jugar('C', 'D', 1, 1)   # empate
        f = self.filas()
        self.assertEqual([f[k]['pts'] for k in 'ABCD'], [3, 0, 1, 1])
        self.assertEqual((f['A']['gf'], f['A']['gc'], f['A']['dg']), (2, 0, 2))
        self.assertEqual((f['A']['g'], f['B']['p'], f['C']['e']), (1, 1, 1))
        self.assertEqual(self.orden()[0], 'A')
        self.assertEqual(self.orden()[-1], 'B')

    def test_solo_cuentan_finalizados_pero_todos_aparecen(self):
        self.jugar('A', 'B', 5, 0, estado='en_vivo')
        filas = self.posiciones(self.fase)
        self.assertEqual(len(filas), 2)
        self.assertEqual({f['pj'] for f in filas}, {0})

    def test_desempate_diferencia_de_goles_primero(self):
        self.jugar('A', 'C', 1, 0)   # A: 3 pts, dg +1
        self.jugar('B', 'D', 3, 0)   # B: 3 pts, dg +3
        self.assertEqual(self.orden()[:2], ['B', 'A'])

    def test_enfrentamiento_directo_antes_que_goles_a_favor(self):
        # A y B: 3 pts y dg 0; B tiene más goles a favor, pero A le ganó directo.
        self.jugar('A', 'B', 1, 0)
        self.jugar('C', 'A', 1, 0)
        self.jugar('B', 'D', 4, 3)
        self.jugar('D', 'C', 2, 0)
        f = self.filas()
        self.assertEqual((f['A']['pts'], f['A']['dg']), (f['B']['pts'], f['B']['dg']))
        self.assertGreater(f['B']['gf'], f['A']['gf'])
        self.assertEqual(self.orden(), ['D', 'A', 'B', 'C'])
        self.assertFalse(any(x['empate_pendiente'] for x in f.values()))

    def test_goles_a_favor_si_los_directos_empatan(self):
        self.jugar('A', 'B', 1, 1)
        self.jugar('A', 'C', 3, 3)
        self.jugar('B', 'D', 2, 2)
        # A y B: 2 pts, dg 0, directo empatado; A tiene más goles a favor. C y D: 1 pt, dg 0, C más goles.
        self.assertEqual(self.orden(), ['A', 'B', 'C', 'D'])
        self.assertFalse(any(x['empate_pendiente'] for x in self.filas().values()))

    def test_empate_total_se_marca_pendiente(self):
        self.jugar('A', 'B', 1, 1)
        self.assertTrue(all(f['empate_pendiente'] for f in self.posiciones(self.fase)))

    def test_walkover_cuenta_3_0(self):
        Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.eq['A'], equipo_b=self.eq['B'], fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'B'},
        )
        f = self.filas()
        self.assertEqual((f['B']['pts'], f['B']['gf'], f['A']['gc'], f['A']['pts']), (3, 3, 3, 0))

    def test_solo_fases_de_grupo(self):
        from ..posiciones import SinTabla
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        with self.assertRaises(SinTabla):
            self.posiciones(final)

    def test_voley_puntos_2_0_y_desempate_por_sets(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        x, y, z = (crear_equipo(voley, i, 'mixto') for i in (11, 12, 13))

        def set_(n, a, b):
            return {'set': n, 'puntos_a': a, 'puntos_b': b}

        def partido(a, b, parciales, sa, sb):
            Partido.objects.create(
                fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), estado='finalizado',
                detalle={'set_actual': sa + sb, 'sets_a': sa, 'sets_b': sb, 'parciales': parciales, 'incidencias': []},
            )
        partido(x, y, [set_(1, 20, 10), set_(2, 20, 15)], 2, 0)
        partido(y, z, [set_(1, 20, 18), set_(2, 15, 20), set_(3, 15, 10)], 2, 1)
        partido(x, z, [set_(1, 18, 20), set_(2, 20, 12), set_(3, 12, 15)], 1, 2)
        filas = {f['equipo'].id: f for f in self.posiciones(fase)}
        self.assertEqual({f['pts'] for f in filas.values()}, {2})      # una victoria cada uno
        self.assertEqual((filas[x.id]['ds'], filas[z.id]['ds'], filas[y.id]['ds']), (1, 0, -1))
        self.assertEqual([f['equipo'].id for f in self.posiciones(fase)], [x.id, z.id, y.id])
