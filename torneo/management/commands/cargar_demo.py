"""Carga un torneo de prueba para revisar el admin y el Livescore. Usar solo en una base de demo (make demo)."""

from datetime import timedelta

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from torneo import reglas
from torneo.models import Ciclo, Disciplina, Equipo, FaseGrupo, Pais, Partido

# Cada país es un ciclo, el mismo en todos los deportes.
CICLO_DE = {
    'Brasil': 1, 'Argentina': 2, 'Francia': 3, 'México': 4, 'Perú': 5,
    'Chile': 6, 'España': 7, 'Japón': 8, 'Italia': 9, 'Marruecos': 10,
}


def futbol(a, b, incidencias=()):
    return {'goles_a': a, 'goles_b': b, 'incidencias': list(incidencias)}


def voley(parciales, fase='grupo'):
    r = reglas.resumen_voley(parciales, fase)
    return {'set_actual': r['set_actual'], 'sets_a': r['sets_a'], 'sets_b': r['sets_b'], 'parciales': parciales}


def sets(*puntos):
    """sets((20, 18), (15, 20)) -> parciales numerados desde 1."""
    return [{'set': n, 'puntos_a': a, 'puntos_b': b} for n, (a, b) in enumerate(puntos, 1)]


class Command(BaseCommand):
    help = 'Carga países, ciclos, equipos y partidos de prueba (fútbol y vóley, con grupos y llaves).'

    @transaction.atomic
    def handle(self, *args, **options):
        if Pais.objects.exists() or Partido.objects.exists():
            raise CommandError('La base ya tiene datos. Este comando es solo para una base de demo vacía (make demo-db).')

        ahora = timezone.now()
        paises = {n: Pais.objects.create(nombre=n) for n in CICLO_DE}
        ciclos = {i: Ciclo.objects.create(nombre=f'{i}.º ciclo', numero_orden=i) for i in range(1, 13)}
        fut = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        vol = Disciplina.objects.create(nombre='Vóley', tipo='voley')

        def equipos(disciplina, genero, *nombres):
            return [
                Equipo.objects.create(disciplina=disciplina, genero=genero, pais=paises[n], ciclo=ciclos[CICLO_DE[n]])
                for n in nombres
            ]

        def fase(disciplina, genero, nombre, tipo):
            return FaseGrupo.objects.create(disciplina=disciplina, genero=genero, nombre=nombre, tipo=tipo)

        def partido(fase, a, b, horas, estado, detalle, **extra):
            return Partido.objects.create(
                fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=ahora + timedelta(hours=horas),
                estado=estado, detalle=detalle, **extra,
            )

        # Fútbol masculino: dos grupos de 4, semifinal y final. El grupo A ya terminó; el B sigue en juego,
        # así que en las llaves el 1.º y 2.º del A están definidos y los del B todavía no.
        grupo_a = fase(fut, 'masculino', 'Grupo A', 'grupo')
        grupo_b = fase(fut, 'masculino', 'Grupo B', 'grupo')
        fase(fut, 'masculino', 'Semifinal', 'eliminatoria')
        fase(fut, 'masculino', 'Final', 'eliminatoria')
        br, ar, fr, mx = equipos(fut, 'masculino', 'Brasil', 'Argentina', 'Francia', 'México')
        pe, ch, es, jp = equipos(fut, 'masculino', 'Perú', 'Chile', 'España', 'Japón')
        partido(grupo_a, br, ar, -30, 'finalizado', futbol(2, 1, [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 14, 'jugador': 'Carlos Pérez'},
            {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 45, 'jugador': 'Luis Gómez'},
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 89, 'jugador': 'Juan Silva'},
        ]))
        partido(grupo_a, fr, mx, -29, 'finalizado', futbol(1, 1))
        partido(grupo_a, ar, fr, -26, 'finalizado', {'walkover': 'A', 'notas_arbitro': 'Francia no llegó a la hora programada.'})
        partido(grupo_a, br, mx, -25, 'finalizado', futbol(1, 0))
        partido(grupo_a, ar, mx, -24, 'finalizado', futbol(3, 1))
        partido(grupo_a, br, fr, -23, 'finalizado', futbol(2, 0))
        partido(grupo_b, pe, ch, -22, 'finalizado', futbol(1, 0))
        partido(grupo_b, es, jp, -21, 'finalizado', futbol(2, 2))
        partido(grupo_b, pe, es, -2, 'en_vivo', futbol(0, 1, [{'equipo': 'B', 'tipo': 'GOL', 'minuto': 31, 'jugador': 'Kylian Díaz'}]))
        partido(grupo_b, ch, jp, 3, 'programado', futbol(0, 0))
        partido(grupo_b, pe, jp, 27, 'programado', futbol(0, 0))
        partido(grupo_b, ch, es, 28, 'programado', futbol(0, 0))

        # Fútbol femenino: un solo partido, que es la final (definido por penales)
        unico = fase(fut, 'femenino', 'Final', 'eliminatoria')
        pe_f, ch_f = equipos(fut, 'femenino', 'Perú', 'Chile')
        partido(unico, pe_f, ch_f, -48, 'finalizado', futbol(1, 1), ganador=ch_f)

        # Vóley mixto: todos contra todos ya terminado (España, Japón, Italia, Marruecos en ese orden),
        # semifinales 1.º vs 4.º y 2.º vs 3.º: una terminada y otra en vivo. La final espera a los ganadores.
        todos = fase(vol, 'mixto', 'Todos contra todos', 'grupo')
        semi = fase(vol, 'mixto', 'Semifinal', 'eliminatoria')
        fase(vol, 'mixto', 'Final', 'eliminatoria')
        es_v, jp_v, it_v, ma_v = equipos(vol, 'mixto', 'España', 'Japón', 'Italia', 'Marruecos')
        partido(todos, es_v, jp_v, -26, 'finalizado', voley(sets((20, 18), (15, 20), (15, 9))))
        partido(todos, jp_v, it_v, -25, 'finalizado', voley(sets((20, 12), (20, 9))))
        partido(todos, es_v, it_v, -24, 'finalizado', voley(sets((20, 10), (20, 15))))
        partido(todos, ma_v, es_v, -23, 'finalizado', voley(sets((10, 20), (12, 20))))
        partido(todos, ma_v, jp_v, -22, 'finalizado', voley(sets((8, 20), (14, 20))))
        partido(todos, ma_v, it_v, -21, 'finalizado', voley(sets((20, 17), (14, 20), (9, 15))))
        partido(semi, es_v, ma_v, -5, 'finalizado', voley(sets((25, 15), (25, 20)), 'eliminatoria'))
        partido(semi, jp_v, it_v, -1, 'en_vivo', voley(sets((25, 22), (10, 8)), 'eliminatoria'))

        self.stdout.write(self.style.SUCCESS(
            f'Demo cargada: {Equipo.objects.count()} equipos y {Partido.objects.count()} partidos.'
        ))
