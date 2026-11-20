"""Carga un torneo de prueba para revisar el admin y el Livescore. Usar solo en una base de demo (make demo)."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from panel.models import Capitan
from panel.roles import GRUPO_MESA
from torneo import gestion, reglas
from torneo.models import Alineacion, CambioEnviado, Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido

# Cada país es un ciclo, el mismo en todos los deportes.
CICLO_DE = {
    'Brasil': 1, 'Argentina': 2, 'Francia': 3, 'México': 4, 'Perú': 5,
    'Chile': 6, 'España': 7, 'Japón': 8, 'Italia': 9, 'Marruecos': 10,
}


ABREVIATURA_DE = {
    'Brasil': 'BRA', 'Argentina': 'ARG', 'Francia': 'FRA', 'México': 'MEX', 'Perú': 'PER',
    'Chile': 'CHI', 'España': 'ESP', 'Japón': 'JPN', 'Italia': 'ITA', 'Marruecos': 'MAR',
}


def futbol(a, b, incidencias=()):
    return {'goles_a': a, 'goles_b': b, 'incidencias': list(incidencias)}


NOMBRES = ['Carlos', 'Luis', 'Juan', 'Diego', 'Mateo', 'Andrés', 'Sergio', 'Pablo', 'Iván', 'Bruno', 'Hugo', 'Marco', 'Rafael', 'Tomás', 'Álvaro']
APELLIDOS = ['Pérez', 'Gómez', 'Silva', 'Rojas', 'Díaz', 'Torres', 'Vargas', 'Ramos', 'Castro', 'Mendoza', 'Flores', 'Cruz', 'Reyes', 'Salas', 'Paredes']


def dni_demo(equipo, n):
    """DNI de prueba: 7 + id del equipo (3 cifras) + número del jugador (4 cifras). Sirve para probar el lector."""
    return f'7{equipo.id:03d}{n:04d}'


def plantel(equipo, semilla, cuantos=15):
    """Jugadores con dorsal 1, 2, 3… y nombres que no se repiten dentro del equipo; `semilla` los distingue de otros equipos.
    Todos con DNI y código de estudiante (U + id del equipo + número), para validarlos escaneando."""
    return [
        Jugador.objects.create(
            equipo=equipo, dorsal=n, nombre=f'{NOMBRES[(n + semilla) % 15]} {APELLIDOS[(n * 4 + semilla) % 15]}',
            dni=dni_demo(equipo, n), codigo=f'U{equipo.id:03d}{n:03d}',
        )
        for n in range(1, cuantos + 1)
    ]


def alinear(partido, *planteles, titulares=11):
    """Los primeros `titulares` de cada plantel (11 en fútbol, 6 en vóley) salen a jugar; el resto, suplentes."""
    for jugadores in planteles:
        for n, j in enumerate(jugadores):
            Alineacion.objects.create(partido=partido, jugador=j, titular=n < titulares)


def verificar_ambos(partido):
    """La Mesa ya validó a todos los jugadores de los dos equipos (las alineaciones quedan validadas y bloqueadas)."""
    for equipo in (partido.equipo_a, partido.equipo_b):
        gestion.verificar(partido, equipo)


def registrar(partido, detalle):
    """Las incidencias nombran a jugadores de la alineación, así que el detalle se guarda después de alinear."""
    partido.detalle = detalle
    partido.save()


def voley(parciales, fase='grupo', incidencias=()):
    r = reglas.resumen_voley(parciales, fase)
    return {
        'set_actual': r['set_actual'], 'sets_a': r['sets_a'], 'sets_b': r['sets_b'],
        'parciales': parciales, 'incidencias': list(incidencias),
    }


def en_set(n, puntos_a, puntos_b, equipo, tipo, jugador=None, entra=None):
    """Incidencia de vóley: el set y el marcador de ese set en ese momento."""
    i = {'equipo': equipo, 'tipo': tipo, 'set': n, 'puntos_a': puntos_a, 'puntos_b': puntos_b}
    if jugador is not None:
        i['jugador'] = jugador.id
    if entra is not None:
        i['entra'] = entra.id
    return i


def sets(*puntos):
    """sets((20, 18), (15, 20)) -> parciales numerados desde 1."""
    return [{'set': n, 'puntos_a': a, 'puntos_b': b} for n, (a, b) in enumerate(puntos, 1)]


class Command(BaseCommand):
    help = 'Carga países, ciclos, equipos y partidos de prueba (fútbol y vóley, con grupos y llaves).'

    @transaction.atomic
    def handle(self, *args, **options):
        if Pais.objects.exists() or Partido.objects.exists():
            raise CommandError('La base ya tiene datos. Este comando es solo para una base de demo vacía (make demo-db).')

        # A la hora en punto: así los partidos «al mismo tiempo» (mismo instante) se ven como un horario redondo.
        ahora = timezone.now().replace(minute=0, second=0, microsecond=0)
        paises = {n: Pais.objects.create(nombre=n, abreviatura=ABREVIATURA_DE[n]) for n in CICLO_DE}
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

        SEDES = {'futbol': 'Cancha de fútbol', 'voley': 'Coliseo'}

        def partido(fase, a, b, horas, estado, detalle, **extra):
            # `a` y `b` pueden ser None: una semifinal o final con hora y sede que aún no sabe quién juega.
            extra.setdefault('sede', SEDES[fase.disciplina.tipo])
            return Partido.objects.create(
                fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=ahora + timedelta(hours=horas),
                estado=estado, detalle=detalle, **extra,
            )

        # Fútbol masculino: dos grupos de 4, semifinal y final. El grupo A ya terminó; el B sigue en juego,
        # así que en las llaves el 1.º y 2.º del A están definidos y los del B todavía no.
        grupo_a = fase(fut, 'masculino', 'Grupo A', 'grupo')
        grupo_b = fase(fut, 'masculino', 'Grupo B', 'grupo')
        semi_f = fase(fut, 'masculino', 'Semifinal', 'eliminatoria')
        final_f = fase(fut, 'masculino', 'Final', 'eliminatoria')
        br, ar, fr, mx = equipos(fut, 'masculino', 'Brasil', 'Argentina', 'Francia', 'México')
        pe, ch, es, jp = equipos(fut, 'masculino', 'Perú', 'Chile', 'España', 'Japón')
        # Con alineación: goles, tarjetas y cambios nombran a jugadores (el suplente que entra a los 70' anota el segundo gol;
        # el expulsado ya tenía amarilla).
        partido_alineado = partido(grupo_a, br, ar, -30, 'finalizado', futbol(0, 0))
        jug_br, jug_ar = plantel(br, 0), plantel(ar, 5)
        alinear(partido_alineado, jug_br, jug_ar)
        registrar(partido_alineado, futbol(2, 1, [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': jug_br[9].id, 'asistencia': jug_br[7].id},
            {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 9, 'jugador': jug_ar[3].id},
            {'equipo': 'B', 'tipo': 'CAMBIO', 'minuto': 16, 'jugador': jug_ar[9].id, 'entra': jug_ar[11].id},
            {'equipo': 'B', 'tipo': 'PENAL', 'minuto': 18, 'jugador': jug_ar[8].id},
            {'equipo': 'B', 'tipo': 'ROJA', 'minuto': 22, 'jugador': jug_ar[3].id},
            {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 24, 'jugador': jug_br[8].id, 'entra': jug_br[13].id},
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 30, 'adicional': 2, 'jugador': jug_br[13].id, 'asistencia': jug_br[10].id},
        ]))
        verificar_ambos(partido_alineado)
        Jugador.objects.filter(pk=jug_ar[14].pk).update(habilitado=False)  # un lesionado, para la lista de inhabilitados
        partido(grupo_a, fr, mx, -29, 'finalizado', futbol(1, 1))
        partido(grupo_a, ar, fr, -26, 'finalizado', {'walkover': 'A', 'notas_arbitro': 'Francia no llegó a la hora programada.'})
        partido(grupo_a, br, mx, -25, 'finalizado', futbol(1, 0))
        partido(grupo_a, ar, mx, -24, 'finalizado', futbol(3, 1))
        partido(grupo_a, br, fr, -23, 'finalizado', futbol(2, 0))
        partido(grupo_b, pe, ch, -22, 'finalizado', futbol(1, 0))
        partido(grupo_b, es, jp, -21, 'finalizado', futbol(2, 2))
        en_vivo = partido(grupo_b, pe, es, -2, 'en_vivo', futbol(0, 0))
        jug_pe, jug_es = plantel(pe, 2), plantel(es, 9)
        alinear(en_vivo, jug_pe, jug_es)
        # Reloj corriendo: el primer tiempo duró 15 minutos y el segundo empezó hace 3 (va por el 19'); si la demo se deja
        # abierta, pasa a tiempo adicional (30+1', 30+2'…) hasta que la Mesa lo finalice.
        inicio = timezone.now() - timedelta(minutes=19)
        registrar(en_vivo, {
            **futbol(0, 1, [
                {'equipo': 'B', 'tipo': 'GOL', 'minuto': 9, 'jugador': jug_es[10].id, 'asistencia': jug_es[8].id},
                {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 14, 'jugador': jug_pe[6].id, 'entra': jug_pe[12].id},
                {'equipo': 'A', 'tipo': 'AMARILLA', 'minuto': 17, 'jugador': jug_pe[5].id},
            ]),
            'reloj': {
                'inicio_1t': inicio.isoformat(), 'fin_1t': (inicio + timedelta(minutes=15)).isoformat(),
                'inicio_2t': (inicio + timedelta(minutes=16)).isoformat(), 'fin': None, 'adicional_1t': 0, 'adicional_2t': 2,
            },
        })
        verificar_ambos(en_vivo)
        # Perú (el capitán de la demo) envía un cambio: la Mesa lo ve en su buzón y lo registra con su minuto.
        CambioEnviado.objects.create(partido=en_vivo, equipo=pe, sale=jug_pe[2], entra=jug_pe[13])
        # Chile y Japón también tienen plantel: así los partidos que vienen se pueden alinear y validar escaneando.
        plantel(ch, 6)
        plantel(jp, 4)
        partido(grupo_b, ch, jp, 3, 'programado', futbol(0, 0))
        # Los dos últimos del grupo B se juegan a la misma hora (en simultáneo).
        partido(grupo_b, pe, jp, 27, 'programado', futbol(0, 0))
        partido(grupo_b, ch, es, 27, 'programado', futbol(0, 0))
        # Semifinales y final ya programadas, sin equipos: se sabrán cuando terminen los grupos.
        partido(semi_f, None, None, 50, 'programado', futbol(0, 0))
        partido(semi_f, None, None, 50, 'programado', futbol(0, 0))
        partido(final_f, None, None, 74, 'programado', futbol(0, 0), sede='Cancha principal')

        # Fútbol femenino: un solo partido, que es la final (definido por penales)
        unico = fase(fut, 'femenino', 'Final', 'eliminatoria')
        pe_f, ch_f = equipos(fut, 'femenino', 'Perú', 'Chile')
        partido(unico, pe_f, ch_f, -48, 'finalizado', futbol(1, 1), ganador=ch_f)

        # Vóley mixto: todos contra todos ya terminado (España, Japón, Italia, Marruecos en ese orden),
        # semifinales 1.º vs 4.º y 2.º vs 3.º: una terminada y otra en vivo. La final espera a los ganadores.
        todos = fase(vol, 'mixto', 'Todos contra todos', 'grupo')
        semi = fase(vol, 'mixto', 'Semifinal', 'eliminatoria')
        final_v = fase(vol, 'mixto', 'Final', 'eliminatoria')
        es_v, jp_v, it_v, ma_v = equipos(vol, 'mixto', 'España', 'Japón', 'Italia', 'Marruecos')
        partido(todos, es_v, jp_v, -26, 'finalizado', voley(sets((20, 18), (15, 20), (15, 9))))
        partido(todos, jp_v, it_v, -25, 'finalizado', voley(sets((20, 12), (20, 9))))
        partido(todos, es_v, it_v, -24, 'finalizado', voley(sets((20, 10), (20, 15))))
        partido(todos, ma_v, es_v, -23, 'finalizado', voley(sets((10, 20), (12, 20))))
        partido(todos, ma_v, jp_v, -22, 'finalizado', voley(sets((8, 20), (14, 20))))
        partido(todos, ma_v, it_v, -21, 'finalizado', voley(sets((20, 17), (14, 20), (9, 15))))
        # Con alineación (6 titulares y 6 suplentes) e incidencias: en vóley el «cuándo» es el set y el marcador de ese set.
        # A es España y B Marruecos: Marruecos pide tiempo yendo abajo, cambia y recibe una amarilla; España ve una roja (punto rival)
        # y un marroquí queda descalificado. En el partido en vivo, un japonés es expulsado del set.
        semi_ya = partido(semi, es_v, ma_v, -5, 'finalizado', voley(sets((25, 15), (25, 20)), 'eliminatoria'))
        jug_es_v, jug_ma_v = plantel(es_v, 3, 12), plantel(ma_v, 7, 12)
        alinear(semi_ya, jug_es_v, jug_ma_v, titulares=6)
        registrar(semi_ya, voley(sets((25, 15), (25, 20)), 'eliminatoria', [
            en_set(1, 12, 6, 'B', 'TIEMPO'),
            en_set(1, 14, 7, 'B', 'CAMBIO', jug_ma_v[3], jug_ma_v[8]),
            en_set(1, 18, 9, 'B', 'AMARILLA', jug_ma_v[4]),
            en_set(2, 14, 12, 'A', 'ROJA', jug_es_v[2]),
            en_set(2, 18, 15, 'B', 'DESCALIFICACION', jug_ma_v[5]),
            en_set(2, 20, 17, 'A', 'CAMBIO', jug_es_v[5], jug_es_v[9]),
        ]))
        verificar_ambos(semi_ya)
        semi_vivo = partido(semi, jp_v, it_v, -1, 'en_vivo', voley(sets((25, 22), (10, 8)), 'eliminatoria'))
        jug_jp_v, jug_it_v = plantel(jp_v, 1, 12), plantel(it_v, 11, 12)
        alinear(semi_vivo, jug_jp_v, jug_it_v, titulares=6)
        registrar(semi_vivo, voley(sets((25, 22), (10, 8)), 'eliminatoria', [
            en_set(1, 18, 14, 'B', 'TIEMPO'),
            en_set(1, 20, 17, 'A', 'CAMBIO', jug_jp_v[1], jug_jp_v[7]),
            en_set(2, 6, 5, 'B', 'AMARILLA', jug_it_v[1]),
            en_set(2, 8, 8, 'A', 'EXPULSION', jug_jp_v[2]),
            en_set(2, 9, 8, 'B', 'CAMBIO', jug_it_v[5], jug_it_v[10]),
        ]))
        verificar_ambos(semi_vivo)
        CambioEnviado.objects.create(partido=semi_vivo, equipo=jp_v, sale=jug_jp_v[3], entra=jug_jp_v[8])

        # La final espera a los ganadores de las semifinales: ya tiene hora y sede.
        partido(final_v, None, None, 72, 'programado', voley([]), sede='Coliseo principal')

        # Un usuario por rol para probar el panel (clave «demo»; esta base nunca es la real).
        Usuario = get_user_model()
        Usuario.objects.create_superuser('admin', password='demo')
        Usuario.objects.create_user('mesa', password='demo').groups.add(Group.objects.get(name=GRUPO_MESA))
        Capitan.objects.create(usuario=Usuario.objects.create_user('capitan', password='demo'), equipo=pe)

        self.stdout.write(self.style.SUCCESS(
            f'Demo cargada: {Equipo.objects.count()} equipos y {Partido.objects.count()} partidos. '
            'Usuarios del panel (clave «demo»): admin, mesa, capitan.'
        ))
        self.stdout.write(
            f'Para probar el lector: los jugadores tienen DNI 7 + id del equipo (3 cifras) + n.º (4 cifras) y código U + id (3) + n.º (3). '
            f'Por ejemplo, el n.º 1 de Perú: DNI {dni_demo(pe, 1)}, código U{pe.id:03d}001.'
        )
