"""Los cambios que envían los capitanes y que la Mesa registra o descarta (`torneo/gestion/cambios.py`)."""

from django.core.exceptions import ValidationError
from django.utils import timezone

from .. import gestion
from ..models import CambioEnviado, Disciplina, FaseGrupo, Jugador, Partido
from .base import convocar, crear_equipo, FutbolBase


class CambiosEnviadosTests(FutbolBase):
    def test_un_cambio_valido(self):
        c = CambioEnviado.objects.create(partido=self.p, equipo=self.a, sale=self.a1, entra=self.a3)
        self.assertEqual(c.estado, 'pendiente')

    def test_un_cambio_invalido(self):
        for datos in (
            {'equipo': self.a, 'sale': self.a1, 'entra': self.a1},  # el mismo
            {'equipo': self.a, 'sale': self.a1, 'entra': self.b1},  # entra uno del rival
            {'equipo': self.b, 'sale': self.a1, 'entra': self.a3},  # no es de ese equipo
        ):
            with self.subTest(datos), self.assertRaises(ValidationError):
                CambioEnviado.objects.create(partido=self.p, **datos)
        sin_alinear = Jugador.objects.create(equipo=self.a, nombre='Fuera', dorsal=8)
        with self.assertRaisesMessage(ValidationError, 'alineación'):
            CambioEnviado.objects.create(partido=self.p, equipo=self.a, sale=self.a1, entra=sin_alinear)

    def test_registrar_lo_pasa_a_incidencia_con_su_minuto(self):
        p = self.en_vivo()
        c = CambioEnviado.objects.create(partido=p, equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.registrar_cambio(c, minuto=25)
        c.refresh_from_db()
        self.assertEqual(c.estado, 'registrado')
        self.assertEqual(
            self.releer().detalle['incidencias'],
            [{'equipo': 'A', 'tipo': 'CAMBIO', 'jugador': self.a1.id, 'entra': self.a3.id, 'minuto': 25}],
        )

    def test_si_no_se_puede_registrar_el_cambio_sigue_pendiente(self):
        p = self.en_vivo()
        c = CambioEnviado.objects.create(partido=p, equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.finalizar(self.releer())  # el partido ya terminó: no se puede registrar
        with self.assertRaises(ValidationError):
            gestion.registrar_cambio(c)
        c.refresh_from_db()
        self.assertEqual(c.estado, 'pendiente')
        self.assertEqual(self.releer().detalle['incidencias'], [])

    def test_descartar_y_no_atender_dos_veces(self):
        c = CambioEnviado.objects.create(partido=self.p, equipo=self.a, sale=self.a1, entra=self.a3)
        gestion.descartar_cambio(c)
        c.refresh_from_db()
        self.assertEqual(c.estado, 'descartado')
        with self.assertRaisesMessage(ValidationError, 'ya se atendió'):
            gestion.descartar_cambio(c)
        with self.assertRaisesMessage(ValidationError, 'ya se atendió'):
            gestion.registrar_cambio(c, minuto=1)

    def test_en_voley_el_cambio_toma_el_set_y_el_marcador(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        a, b = crear_equipo(voley, 5, 'mixto'), crear_equipo(voley, 6, 'mixto')
        j1, j2 = (Jugador.objects.create(equipo=a, nombre=f'V{n}', dorsal=n) for n in (1, 2))
        p = Partido.objects.create(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), estado='en_vivo')
        convocar(p, j1)
        convocar(p, j2, titular=False)  # entra el suplente
        for _ in range(5):
            gestion.punto_voley(Partido.objects.get(pk=p.pk), 'A', 1)
        c = CambioEnviado.objects.create(partido=p, equipo=a, sale=j1, entra=j2)
        gestion.registrar_cambio(c)
        i = Partido.objects.get(pk=p.pk).detalle['incidencias'][0]
        self.assertEqual((i['tipo'], i['set'], i['puntos_a'], i['puntos_b']), ('CAMBIO', 1, 5, 0))
