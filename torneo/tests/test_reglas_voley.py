"""Las reglas de vóley (`torneo/reglas.py`): sets al mejor de 3, puntos por set y ventaja de 2."""

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase


class ReglasVoleyTests(SimpleTestCase):
    def test_set_posible(self):
        from ..reglas import set_posible
        for a, b in [(20, 10), (20, 18), (21, 19), (30, 28), (19, 19), (21, 20), (0, 0), (20, 0)]:
            self.assertTrue(set_posible(a, b, 20), (a, b))
        for a, b in [(25, 10), (22, 19), (21, 10), (23, 20)]:
            self.assertFalse(set_posible(a, b, 20), (a, b))

    def test_objetivos_por_fase(self):
        from ..reglas import resumen_voley
        grupo = [{'set': 1, 'puntos_a': 20, 'puntos_b': 18}, {'set': 2, 'puntos_a': 12, 'puntos_b': 20},
                 {'set': 3, 'puntos_a': 15, 'puntos_b': 13}]
        r = resumen_voley(grupo, 'grupo')
        self.assertEqual((r['sets_a'], r['sets_b'], r['set_actual'], r['terminado']), (2, 1, 3, True))
        with self.assertRaises(ValidationError):  # en eliminatoria el set 1 va a 25
            resumen_voley(grupo, 'eliminatoria')

    def test_sets_a_25_en_eliminatoria_y_tercero_a_15(self):
        from ..reglas import resumen_voley
        r = resumen_voley([
            {'set': 1, 'puntos_a': 25, 'puntos_b': 23}, {'set': 2, 'puntos_a': 20, 'puntos_b': 25},
            {'set': 3, 'puntos_a': 9, 'puntos_b': 11},
        ], 'eliminatoria')
        self.assertEqual((r['sets_a'], r['sets_b'], r['terminado']), (1, 1, False))
        self.assertEqual(r['set_actual'], 3)

    def test_rechaza_sets_de_mas_o_en_desorden(self):
        from ..reglas import resumen_voley
        malos = [
            [{'set': 1, 'puntos_a': 20, 'puntos_b': 0}, {'set': 2, 'puntos_a': 20, 'puntos_b': 0},
             {'set': 3, 'puntos_a': 1, 'puntos_b': 0}],  # ya estaba decidido
            [{'set': 2, 'puntos_a': 20, 'puntos_b': 0}],  # falta el set 1
            [{'set': 1, 'puntos_a': 10, 'puntos_b': 9}, {'set': 2, 'puntos_a': 0, 'puntos_b': 0}],  # set 1 sin terminar
        ]
        for parciales in malos:
            with self.subTest(parciales=parciales), self.assertRaises(ValidationError):
                resumen_voley(parciales, 'grupo')
