"""El comando `cargar_demo`."""

from django.test import TestCase

from ..models import Alineacion, Partido


class CargarDemoTests(TestCase):
    def test_carga_datos_validos_y_no_pisa_una_base_con_datos(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        call_command('cargar_demo', stdout=StringIO())
        self.assertEqual(Partido.objects.count(), 25)
        self.assertEqual(Alineacion.objects.count(), 108)  # dos partidos de fútbol (15 por equipo) y dos de vóley (12)
        for p in Partido.objects.select_related('fase_grupo__disciplina', 'equipo_a', 'equipo_b'):
            p.full_clean()  # todo el material de demo cumple las reglas del modelo
        with self.assertRaises(CommandError):
            call_command('cargar_demo', stdout=StringIO())
