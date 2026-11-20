"""Iniciar, finalizar y reabrir un partido, y el cierre de cada tiempo (`torneo/gestion/estado.py`)."""

from django.core.exceptions import ValidationError
from django.utils import timezone

from .. import gestion
from ..models import FaseGrupo, Partido
from .base import FutbolBase


class EstadoTests(FutbolBase):
    def test_iniciar_solo_un_programado(self):
        gestion.iniciar(self.p)
        self.assertEqual(self.releer().estado, 'en_vivo')
        with self.assertRaises(ValidationError):
            gestion.iniciar(self.releer())

    def test_no_se_anota_nada_sin_iniciar_ni_terminado(self):
        with self.assertRaisesMessage(ValidationError, 'inícialo primero'):
            gestion.agregar_incidencia(self.p, 'A', 'GOL', jugador=self.a1.id, minuto=5)
        p = self.en_vivo()
        gestion.finalizar(p)
        with self.assertRaisesMessage(ValidationError, 'reábrelo'):
            gestion.agregar_incidencia(self.releer(), 'A', 'GOL', minuto=5)

    def test_finalizar_y_reabrir(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'GOL', jugador=self.a1.id, minuto=10)
        gestion.finalizar(self.releer())
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', self.a.id))
        gestion.reabrir(p)
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('en_vivo', None))

    def test_empate_en_grupos_no_pide_ganador(self):
        gestion.finalizar(self.en_vivo())
        p = self.releer()
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', None))

    def test_eliminatoria_empatada_exige_penales(self):
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=final, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(), estado='en_vivo')
        with self.assertRaisesMessage(ValidationError, 'penales'):
            gestion.finalizar(p)
        p = Partido.objects.get(pk=p.pk)
        self.assertEqual(p.estado, 'en_vivo')  # no se guardó
        gestion.finalizar(p, desempate='B')
        p = Partido.objects.get(pk=p.pk)
        self.assertEqual((p.estado, p.ganador_id), ('finalizado', self.b.id))

    def test_el_desempate_se_ignora_si_el_resultado_decide(self):
        p = self.en_vivo()
        gestion.agregar_incidencia(p, 'A', 'GOL', minuto=3)
        gestion.finalizar(self.releer(), desempate='B')
        self.assertEqual(self.releer().ganador_id, self.a.id)

    def test_reabrir_un_walkover_no_se_puede(self):
        p = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'A'},
        )
        with self.assertRaisesMessage(ValidationError, 'walkover'):
            gestion.reabrir(p)
