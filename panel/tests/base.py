"""Lo que comparten los tests del panel: los usuarios y roles de ejemplo y la base de cada pantalla (Mesa y Capitán)."""

from pathlib import Path

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from torneo.models import Alineacion, Disciplina, FaseGrupo, Jugador, Partido
from torneo.tests.base import crear_equipo

from .. import roles
from ..models import Capitan


Usuario = get_user_model()


RAIZ = Path(__file__).resolve().parent.parent.parent


class Datos(TestCase):
    """Un torneo mínimo y un usuario de cada rol."""

    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_superuser('admin', password='x')
        cls.mesa = Usuario.objects.create_user('mesa', password='x')
        cls.mesa.groups.add(Group.objects.get(name=roles.GRUPO_MESA))
        cls.capi = Usuario.objects.create_user('capi', password='x')
        cls.sin_rol = Usuario.objects.create_user('nadie', password='x')

        cls.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        cls.fase = FaseGrupo.objects.create(disciplina=cls.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        cls.a, cls.b, cls.c = (crear_equipo(cls.futbol, n) for n in (1, 2, 3))
        cls.propio = Partido.objects.create(fase_grupo=cls.fase, equipo_a=cls.a, equipo_b=cls.b, fecha_hora=timezone.now())
        cls.ajeno = Partido.objects.create(fase_grupo=cls.fase, equipo_a=cls.b, equipo_b=cls.c, fecha_hora=timezone.now())
        cls.jugador = Jugador.objects.create(equipo=cls.a, nombre='Capitán Uno', dorsal=10)
        Capitan.objects.create(usuario=cls.capi, equipo=cls.a)


class MesaBase(Datos):
    """Un partido de fútbol con alineaciones y uno de vóley, y la Mesa dentro."""

    def setUp(self):
        self.client.force_login(self.mesa)
        self.a1 = Jugador.objects.create(equipo=self.a, nombre='Ana Uno', dorsal=1)
        self.a2 = Jugador.objects.create(equipo=self.a, nombre='Ana Dos', dorsal=2)
        self.b1 = Jugador.objects.create(equipo=self.b, nombre='Beto Uno', dorsal=1)
        for j in (self.a1, self.a2, self.b1):
            Alineacion.objects.create(partido=self.propio, jugador=j, titular=True)
        self.url = reverse('panel:partido', args=[self.propio.pk])
        self.accion = reverse('panel:accion', args=[self.propio.pk])

    def hacer(self, accion, **datos):
        if accion == 'iniciar':
            datos.setdefault('forzar', '1')  # estas pruebas no validan alineaciones; la regla tiene sus propios tests
        return self.client.post(self.accion, {'accion': accion, **datos}, follow=True)

    def releer(self):
        return Partido.objects.get(pk=self.propio.pk)


class CapitanBase(Datos):
    """El capitán de `a` (país 1) con tres jugadores; su partido `propio` contra `b`, y el partido `ajeno` (b vs c)."""

    def setUp(self):
        self.client.force_login(self.capi)
        self.a1, self.a2, self.a3 = (Jugador.objects.create(equipo=self.a, nombre=f'Ana {n}', dorsal=n) for n in (1, 2, 3))
        self.b1, self.b2 = (Jugador.objects.create(equipo=self.b, nombre=f'Beto {n}', dorsal=n) for n in (1, 2))
        self.url = reverse('panel:capitan_partido', args=[self.propio.pk])

    def datos(self, **roles_):
        """Los campos del formulario de alineación de `a`: {'a1': 'titular', ...}; los demás, no convocados."""
        d = {f'a-j{j.id}': '' for j in (self.a1, self.a2, self.a3, self.jugador)}
        d.update({f'a-j{getattr(self, n).id}': rol for n, rol in roles_.items()})
        return d

    def convocados_de_a(self):
        return set(Alineacion.objects.filter(partido=self.propio, jugador__equipo=self.a).values_list('jugador_id', flat=True))

    def releer(self):
        return Partido.objects.get(pk=self.propio.pk)
