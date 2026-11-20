import itertools

from django.core import serializers
from django.core.management.base import BaseCommand, CommandError

from torneo.models import Partido
from torneo.seed import MODELOS, RUTA


class Command(BaseCommand):
    help = 'Guarda la base actual como seed (torneo/fixtures/seed.json): la estructura del torneo, sin jugadores ni usuarios.'

    def add_arguments(self, parser):
        parser.add_argument('--salida', default=str(RUTA), help='Dónde escribirlo (por defecto, el seed del repo).')

    def handle(self, *args, **opciones):
        jugados = Partido.objects.exclude(estado='programado').count()
        if jugados:
            raise CommandError(f'Hay {jugados} partido(s) que ya empezaron: el seed es el torneo antes de empezar.')
        objetos = itertools.chain.from_iterable(modelo.objects.order_by('pk') for modelo in MODELOS)
        texto = serializers.serialize('json', objetos, indent=2)
        with open(opciones['salida'], 'w', encoding='utf-8') as f:
            f.write(texto + '\n')
        cuentas = ', '.join(f'{modelo._meta.verbose_name_plural}: {modelo.objects.count()}' for modelo in MODELOS)
        self.stdout.write(self.style.SUCCESS(f'Seed guardado en {opciones["salida"]} ({cuentas}).'))
