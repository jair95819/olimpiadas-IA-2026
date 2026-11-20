from django.core.management import call_command
from django.core.management.base import BaseCommand

from torneo.models import Pais, Partido
from torneo.seed import RUTA


class Command(BaseCommand):
    help = (
        'Carga el seed (torneo/fixtures/seed.json) si la base está vacía. Si ya hay países o partidos no hace nada: '
        'nunca pisa datos. Corre en cada arranque en Render, donde el plan gratis no tiene terminal.'
    )

    def handle(self, *args, **opciones):
        if Pais.objects.exists() or Partido.objects.exists():
            self.stdout.write('La base ya tiene datos: no se carga el seed.')
            return
        call_command('loaddata', str(RUTA), verbosity=0)
        self.stdout.write(self.style.SUCCESS(f'Seed cargado: {Pais.objects.count()} países, {Partido.objects.count()} partidos.'))
