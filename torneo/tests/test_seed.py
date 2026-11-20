"""El seed: la estructura del torneo en el repo, que se carga sola en una base vacía y nunca pisa datos."""

import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.utils import timezone

from ..models import Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido
from ..seed import MODELOS, RUTA
from .base import crear_equipo


class ElArchivoDelSeedTests(TestCase):
    def test_solo_lleva_estructura_del_torneo(self):
        permitidos = {f'torneo.{modelo._meta.model_name}' for modelo in MODELOS}
        modelos = {objeto['model'] for objeto in json.loads(RUTA.read_text())}
        self.assertEqual(modelos - permitidos, set())

    def test_no_lleva_jugadores_ni_datos_personales(self):
        texto = RUTA.read_text()
        self.assertNotIn('torneo.jugador', texto)
        self.assertNotIn('"dni"', texto)
        self.assertNotIn('"codigo"', texto)
        self.assertNotIn('password', texto)

    def test_es_un_torneo_sin_jugar(self):
        partidos = [o for o in json.loads(RUTA.read_text()) if o['model'] == 'torneo.partido']
        self.assertTrue(partidos)
        self.assertEqual({p['fields']['estado'] for p in partidos}, {'programado'})

    def test_las_banderas_apuntan_a_archivos_que_existen(self):
        carpeta = RUTA.parents[2] / 'frontend' / 'public' / 'banderas'
        for objeto in json.loads(RUTA.read_text()):
            if objeto['model'] == 'torneo.pais' and objeto['fields']['bandera']:
                self.assertTrue((carpeta / Path(objeto['fields']['bandera']).name).exists(), objeto['fields']['nombre'])


class CargarSeedTests(TestCase):
    def cargar(self):
        salida = StringIO()
        call_command('cargar_seed', stdout=salida)
        return salida.getvalue()

    def test_carga_la_estructura_en_una_base_vacia(self):
        self.assertIn('Seed cargado', self.cargar())
        self.assertTrue(Pais.objects.exists() and Ciclo.objects.exists() and Disciplina.objects.exists())
        self.assertTrue(FaseGrupo.objects.exists() and Equipo.objects.exists() and Partido.objects.exists())
        self.assertFalse(Jugador.objects.exists())
        self.assertFalse(Partido.objects.exclude(estado='programado').exists())

    def test_cada_partido_cargado_pasa_las_reglas_del_modelo(self):
        self.cargar()
        for partido in Partido.objects.all():
            partido.full_clean()

    def test_cargarlo_otra_vez_no_duplica_ni_pisa_nada(self):
        self.cargar()
        paises = Pais.objects.count()
        Pais.objects.filter(nombre='Portugal').update(abreviatura='XYZ')
        self.assertIn('ya tiene datos', self.cargar())
        self.assertEqual(Pais.objects.count(), paises)
        self.assertEqual(Pais.objects.get(nombre='Portugal').abreviatura, 'XYZ')

    def test_no_carga_nada_si_la_base_ya_tiene_datos(self):
        Pais.objects.create(nombre='Chile')
        self.assertIn('ya tiene datos', self.cargar())
        self.assertEqual(list(Pais.objects.values_list('nombre', flat=True)), ['Chile'])

    def test_despues_del_seed_se_puede_seguir_creando(self):
        # loaddata deja las secuencias al día: un país nuevo no choca con los ids del seed.
        self.cargar()
        Pais.objects.create(nombre='Chile')
        Partido.objects.create(
            fase_grupo=FaseGrupo.objects.first(), fecha_hora=timezone.now(),
        )


class ExportarSeedTests(TestCase):
    def test_exporta_y_lo_exportado_se_vuelve_a_cargar_igual(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        a, b = crear_equipo(futbol, 1), crear_equipo(futbol, 2)
        fase = FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        Partido.objects.create(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), sede='Cancha 1')
        Jugador.objects.create(equipo=a, nombre='Uno', dorsal=9, dni='12345678', codigo='C-1')
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / 'seed.json'
            call_command('exportar_seed', salida=str(ruta), stdout=StringIO())
            texto = ruta.read_text()
        self.assertNotIn('12345678', texto)  # el jugador y su DNI no salen
        self.assertNotIn('torneo.jugador', texto)
        self.assertEqual({o['model'] for o in json.loads(texto)}, {f'torneo.{m._meta.model_name}' for m in MODELOS})

    def test_se_niega_si_hay_partidos_que_ya_empezaron(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        a, b = crear_equipo(futbol, 1), crear_equipo(futbol, 2)
        fase = FaseGrupo.objects.create(disciplina=futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        Partido.objects.create(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), estado='en_vivo')
        with self.assertRaisesMessage(CommandError, 'ya empezaron'):
            call_command('exportar_seed', salida='/dev/null', stdout=StringIO())
