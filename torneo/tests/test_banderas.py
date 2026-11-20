"""Las banderas son archivos propios (frontend/public/banderas/): el país guarda cuál, y no un enlace a otro sitio."""

import importlib
from pathlib import Path

from django.core.exceptions import ValidationError
from django.test import TestCase

from ..models import Pais

CARPETA = Path(__file__).resolve().parents[2] / 'frontend' / 'public' / 'banderas'


class BanderaDelPaisTests(TestCase):
    def test_sin_bandera_no_hay_direccion(self):
        pais = Pais.objects.create(nombre='Chile')
        self.assertEqual(pais.bandera, '')
        self.assertEqual(pais.bandera_url, '')

    def test_la_direccion_sale_de_los_estaticos(self):
        pais = Pais.objects.create(nombre='Portugal', bandera='banderas/portugal.webp')
        self.assertEqual(pais.bandera_url, '/static/banderas/portugal.webp')

    def test_clean_acepta_un_archivo_que_existe_y_la_ausencia(self):
        Pais(nombre='Portugal', bandera='banderas/portugal.webp').full_clean()
        Pais(nombre='Chile').full_clean()

    def test_clean_rechaza_un_archivo_que_no_existe(self):
        with self.assertRaisesMessage(ValidationError, 'No existe el archivo'):
            Pais(nombre='Chile', bandera='banderas/chile.webp').full_clean()

    def test_clean_rechaza_un_enlace_externo(self):
        with self.assertRaises(ValidationError):
            Pais(nombre='Chile', bandera='https://ejemplo.test/chile.png').full_clean()


class ArchivosDeBanderasTests(TestCase):
    def test_hay_banderas_y_son_ligeras(self):
        archivos = sorted(CARPETA.glob('*.webp'))
        self.assertGreaterEqual(len(archivos), 8)
        for archivo in archivos:
            self.assertLess(archivo.stat().st_size, 20_000, f'{archivo.name} pesa demasiado para verse a 84×56 px como mucho')

    def test_la_migracion_apunta_a_archivos_que_existen(self):
        migracion = importlib.import_module('torneo.migrations.0010_pais_bandera_propia')
        for pais, ruta in migracion.ARCHIVO_DE.items():
            self.assertTrue((CARPETA / Path(ruta).name).exists(), f'{pais}: falta {ruta}')
