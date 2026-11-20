"""Mesa de Control: la Competición (partidos, grupos, eliminatoria y estadísticas)."""

from django.urls import reverse
from django.utils import timezone

from torneo.models import FaseGrupo, Partido

from .base import MesaBase


class CompeticionDeLaMesaTests(MesaBase):
    """La Mesa de Control también ve cómo va el evento: la misma Competición del capitán, y cada partido lleva a su gestión."""

    def setUp(self):
        super().setUp()
        self.fase_final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        self.sin_equipos = Partido.objects.create(fase_grupo=self.fase_final, fecha_hora=timezone.now() + timezone.timedelta(days=2))
        self.url_competicion = reverse('panel:mesa_competicion')

    def test_la_mesa_la_ve_y_esta_en_su_menu(self):
        r = self.client.get(self.url_competicion)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'Partidos, tablas, eliminatoria y estadísticas')
        self.assertContains(r, f'href="{self.url_competicion}" aria-current="page">Competición</a>')

    def test_ve_toda_la_competicion_sin_resaltar_equipos(self):
        r = self.client.get(self.url_competicion)
        self.assertEqual(r.context['elegida']['nombre'], 'Fútbol masculino')
        self.assertContains(r, 'País 3')
        tablas = self.client.get(self.url_competicion, {'vista': 'tablas'})
        self.assertNotContains(tablas, 'class="propia')  # no hay «mi equipo»

    def test_cada_partido_lleva_a_su_gestion(self):
        r = self.client.get(self.url_competicion)
        self.assertContains(r, f'href="{reverse("panel:partido", args=[self.propio.pk])}"')
        self.assertNotContains(r, reverse('panel:competicion_partido', args=[self.propio.pk]))  # no al detalle del capitán

    def test_un_partido_sin_equipos_se_ve_pero_no_lleva_a_ningun_lado(self):
        r = self.client.get(self.url_competicion, {'vista': 'eliminatoria'})
        self.assertNotContains(r, reverse('panel:partido', args=[self.sin_equipos.pk]))
        self.assertContains(r, 'Por definir')

    def test_las_llaves_de_la_mesa_llevan_a_la_gestion(self):
        r = self.client.get(self.url_competicion, {'vista': 'eliminatoria'})
        self.assertContains(r, 'llave-movil')
        Partido.objects.filter(pk=self.sin_equipos.pk).update(equipo_a=self.a, equipo_b=self.b)
        r = self.client.get(self.url_competicion, {'vista': 'eliminatoria'})
        self.assertContains(r, f'<a href="{reverse("panel:partido", args=[self.sin_equipos.pk])}" class="llave-cruce es-final">')

    def test_la_mesa_ve_las_estadisticas_de_la_competicion(self):
        Partido.objects.filter(pk=self.propio.pk).update(estado='finalizado', detalle={'goles_a': 1, 'goles_b': 0, 'incidencias': [
            {'tipo': 'GOL', 'minuto': 5, 'equipo': 'A', 'jugador': self.a1.id, 'asistencia': self.a2.id},
            {'tipo': 'ROJA', 'minuto': 20, 'equipo': 'B', 'jugador': self.b1.id},
        ]})
        r = self.client.get(self.url_competicion, {'vista': 'estadisticas'})
        self.assertEqual(r.status_code, 200)
        self.assertEqual([f['fila']['jugador'] for f in r.context['estadistica_filas']], [self.a1])
        self.assertContains(r, 'Ana Uno')
        self.assertNotContains(r, 'class="propia"')  # la Mesa no tiene «mi equipo»
        rojas = self.client.get(self.url_competicion, {'vista': 'estadisticas', 'tabla': 'rojas'})
        self.assertEqual([f['fila']['jugador'] for f in rojas.context['estadistica_filas']], [self.b1])

    def test_el_administrador_pasa_y_el_capitan_no(self):
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get(self.url_competicion).status_code, 200)
        self.client.force_login(self.capi)
        self.assertEqual(self.client.get(self.url_competicion).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.url_competicion).status_code, 302)

    def test_la_del_capitan_sigue_llevando_a_su_detalle(self):
        self.client.force_login(self.capi)
        r = self.client.get(reverse('panel:competicion'))
        self.assertContains(r, reverse('panel:competicion_partido', args=[self.propio.pk]))
