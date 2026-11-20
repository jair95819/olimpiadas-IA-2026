"""Lo que comparten los tests del dominio: equipos de ejemplo, detalles de ejemplo y la base de los partidos de fútbol."""

from datetime import datetime, timedelta, timezone as zona

from django.test import TestCase
from django.utils import timezone

from .. import gestion
from ..models import Alineacion, Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido


# Ejemplos tal como los definió Jair.
FUTBOL = {
    'goles_a': 2, 'goles_b': 1,
    'incidencias': [
        {'equipo': 'A', 'tipo': 'GOL', 'minuto': 14},
        {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 12},
        {'equipo': 'A', 'tipo': 'GOL', 'minuto': 29},
    ],
}


VOLEY = {
    'set_actual': 3, 'sets_a': 2, 'sets_b': 1,
    'parciales': [
        {'set': 1, 'puntos_a': 25, 'puntos_b': 19},
        {'set': 2, 'puntos_a': 23, 'puntos_b': 25},
        {'set': 3, 'puntos_a': 15, 'puntos_b': 11},
    ],
    'incidencias': [],
}


WALKOVER = {'walkover': 'B', 'notas_arbitro': 'El equipo A no llegó a la hora programada.'}  # gana B


def crear_equipo(disciplina, n, genero='masculino'):
    return Equipo.objects.create(
        disciplina=disciplina,
        genero=genero,
        ciclo=Ciclo.objects.get_or_create(nombre=f'Ciclo {n}', numero_orden=n)[0],
        pais=Pais.objects.get_or_create(nombre=f'País {n}')[0],
    )


T0 = datetime(2026, 11, 18, 17, 0, tzinfo=zona.utc)  # una hora fija para probar el reloj


def en(minutos, segundos=0):
    return T0 + timedelta(minutes=minutos, seconds=segundos)


def convocar(partido, *jugadores, titular=True):
    for j in jugadores:
        Alineacion.objects.create(partido=partido, jugador=j, titular=titular)


class FutbolBase(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b = crear_equipo(self.futbol, 1), crear_equipo(self.futbol, 2)
        self.a1, self.a2, self.a3 = (Jugador.objects.create(equipo=self.a, nombre=f'A{n}', dorsal=n) for n in (1, 2, 3))
        self.b1, self.b2 = (Jugador.objects.create(equipo=self.b, nombre=f'B{n}', dorsal=n) for n in (1, 2))
        self.p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        convocar(self.p, self.a1, self.a2, self.b1)
        convocar(self.p, self.a3, titular=False)

    def en_vivo(self):
        gestion.iniciar(self.p)
        return Partido.objects.get(pk=self.p.pk)

    def releer(self):
        return Partido.objects.get(pk=self.p.pk)
