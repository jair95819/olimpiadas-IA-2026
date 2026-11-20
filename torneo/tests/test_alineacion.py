"""La alineación de un partido: modelo, formulario y pantalla."""

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .. import detalle as dj
from ..models import Alineacion, Disciplina, FaseGrupo, Jugador, Partido
from .base import crear_equipo


class AlineacionTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b, self.c = (crear_equipo(self.futbol, n) for n in (1, 2, 3))
        self.a1 = Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=9)
        self.b1 = Jugador.objects.create(equipo=self.b, nombre='Tres', dorsal=7)
        self.ajeno = Jugador.objects.create(equipo=self.c, nombre='Ajeno', dorsal=1)
        self.partido = Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(),
        )

    def gol(self, lado='A', jugador=None):
        incidencia = {'equipo': lado, 'tipo': 'GOL', 'minuto': 5, **({'jugador': jugador.id} if jugador else {})}
        return {'goles_a': 1, 'goles_b': 0, 'incidencias': [incidencia]}

    # -- la alineación
    def test_jugador_de_cualquiera_de_los_equipos_entra(self):
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        Alineacion.objects.create(partido=self.partido, jugador=self.b1, titular=False)
        self.assertEqual(self.partido.alineacion.count(), 2)

    def test_jugador_de_otro_equipo_rechazado(self):
        with self.assertRaises(ValidationError):
            Alineacion.objects.create(partido=self.partido, jugador=self.ajeno)

    def test_tambien_en_voley(self):
        fase = FaseGrupo.objects.create(disciplina=self.voley, genero='mixto', nombre='Grupo A', tipo='grupo')
        va, vb = crear_equipo(self.voley, 5, 'mixto'), crear_equipo(self.voley, 6, 'mixto')
        jugador = Jugador.objects.create(equipo=va, nombre='Voleibolista')
        partido = Partido.objects.create(fase_grupo=fase, equipo_a=va, equipo_b=vb, fecha_hora=timezone.now())
        Alineacion.objects.create(partido=partido, jugador=jugador)
        with self.assertRaises(ValidationError):  # pero solo de los equipos del partido
            Alineacion.objects.create(partido=partido, jugador=self.a1)

    def test_bd_rechaza_al_mismo_jugador_dos_veces_en_un_partido(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Alineacion.objects.bulk_create([
                Alineacion(partido=self.partido, jugador=self.a1), Alineacion(partido=self.partido, jugador=self.a1),
            ])

    def test_jugador_con_alineaciones_no_se_borra(self):
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        with self.assertRaises(models.ProtectedError):
            self.a1.delete()

    # -- las incidencias que nombran jugadores
    def test_incidencia_con_jugador_convocado_de_su_equipo_se_guarda(self):
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        self.partido.detalle = self.gol('A', self.a1)
        self.partido.save()

    def test_incidencia_con_jugador_fuera_de_la_alineacion_rechazada(self):
        self.partido.detalle = self.gol('A', self.a1)
        with self.assertRaisesMessage(ValidationError, 'no está en la alineación'):
            self.partido.save()

    def test_incidencia_con_jugador_del_otro_equipo_rechazada(self):
        Alineacion.objects.create(partido=self.partido, jugador=self.b1)
        self.partido.detalle = self.gol('A', self.b1)  # el gol se anota al equipo A pero el jugador es de B
        with self.assertRaises(ValidationError):
            self.partido.save()

    def test_quien_asiste_debe_estar_convocado_en_el_mismo_equipo(self):
        a2 = Jugador.objects.create(equipo=self.a, nombre='Asistente', dorsal=10)
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        self.partido.detalle = {**self.gol('A', self.a1), 'incidencias': [{**self.gol('A', self.a1)['incidencias'][0], 'asistencia': a2.id}]}
        with self.assertRaisesMessage(ValidationError, 'no está en la alineación'):  # a2 no está convocado
            self.partido.save()
        Alineacion.objects.create(partido=self.partido, jugador=a2, titular=False)
        self.partido.save()
        Alineacion.objects.create(partido=self.partido, jugador=self.b1)
        self.partido.detalle['incidencias'][0]['asistencia'] = self.b1.id  # convocado, pero del otro equipo
        with self.assertRaises(ValidationError):
            self.partido.save()

    def test_incidencia_anonima_no_exige_alineacion(self):
        self.partido.detalle = self.gol('A')
        self.partido.save()

    # -- cambios: tanto el que sale como el que entra deben estar convocados en ese equipo
    def cambio(self, sale, entra):
        return {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': sale.id, 'entra': entra.id},
        ]}

    def test_cambio_entre_convocados_del_equipo_se_guarda(self):
        a2 = Jugador.objects.create(equipo=self.a, nombre='Suplente', dorsal=12)
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        Alineacion.objects.create(partido=self.partido, jugador=a2, titular=False)
        self.partido.detalle = self.cambio(self.a1, a2)
        self.partido.save()

    def test_cambio_cuyo_suplente_no_esta_convocado_rechazado(self):
        a2 = Jugador.objects.create(equipo=self.a, nombre='Sin convocar', dorsal=12)
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        self.partido.detalle = self.cambio(self.a1, a2)
        with self.assertRaisesMessage(ValidationError, 'no está en la alineación'):
            self.partido.save()

    def test_cambio_con_el_que_entra_del_otro_equipo_rechazado(self):
        Alineacion.objects.create(partido=self.partido, jugador=self.a1)
        Alineacion.objects.create(partido=self.partido, jugador=self.b1, titular=False)
        self.partido.detalle = self.cambio(self.a1, self.b1)
        with self.assertRaises(ValidationError):
            self.partido.save()

    # -- vóley: las incidencias nombran a jugadores de su alineación igual que en fútbol
    def partido_de_voley(self):
        fase = FaseGrupo.objects.create(disciplina=self.voley, genero='mixto', nombre='Grupo A', tipo='grupo')
        va, vb = crear_equipo(self.voley, 5, 'mixto'), crear_equipo(self.voley, 6, 'mixto')
        titular = Jugador.objects.create(equipo=va, nombre='Titular', dorsal=1)
        suplente = Jugador.objects.create(equipo=va, nombre='Suplente', dorsal=7)
        partido = Partido.objects.create(fase_grupo=fase, equipo_a=va, equipo_b=vb, fecha_hora=timezone.now())
        return partido, titular, suplente

    def test_voley_cambio_y_tarjeta_de_convocados_se_guardan(self):
        partido, titular, suplente = self.partido_de_voley()
        Alineacion.objects.create(partido=partido, jugador=titular)
        Alineacion.objects.create(partido=partido, jugador=suplente, titular=False)
        partido.detalle = {**dj.plantilla('voley'), 'incidencias': [
            {'equipo': 'A', 'tipo': 'AMARILLA', 'set': 1, 'puntos_a': 5, 'puntos_b': 4, 'jugador': titular.id},
            {'equipo': 'A', 'tipo': 'CAMBIO', 'set': 1, 'puntos_a': 9, 'puntos_b': 4, 'jugador': titular.id, 'entra': suplente.id},
        ]}
        partido.save()

    def test_voley_jugador_no_convocado_rechazado(self):
        partido, titular, _ = self.partido_de_voley()
        partido.detalle = {**dj.plantilla('voley'), 'incidencias': [
            {'equipo': 'A', 'tipo': 'ROJA', 'set': 1, 'puntos_a': 5, 'puntos_b': 4, 'jugador': titular.id},
        ]}
        with self.assertRaisesMessage(ValidationError, 'del set 1 (5-4)'):
            partido.save()


class AlineacionAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', password='x'))
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b = crear_equipo(self.futbol, 1), crear_equipo(self.futbol, 2)
        self.a1 = Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=9)
        self.a2 = Jugador.objects.create(equipo=self.a, nombre='Dos', dorsal=10)
        self.b1 = Jugador.objects.create(equipo=self.b, nombre='Tres', dorsal=7)
        self.p = Partido.objects.create(fase_grupo=fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.url = reverse('panel:alineacion', args=[self.p.pk])

    def guardar(self, **roles):
        """roles: {'a1': 'titular', 'b1': 'suplente'}; los jugadores que no se nombran quedan sin convocar."""
        datos = {f'a-j{j.id}': '' for j in (self.a1, self.a2, self.b1)}
        datos.update({f'a-j{getattr(self, n).id}': rol for n, rol in roles.items()})
        return self.client.post(self.url, datos)

    def marcador(self, filas):
        datos = {
            'g-estado': 'en_vivo', 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': '',
            'd-goles_a': 1, 'd-goles_b': 0,
            'f-TOTAL_FORMS': len(filas), 'f-INITIAL_FORMS': 0, 'f-MIN_NUM_FORMS': 0, 'f-MAX_NUM_FORMS': 1000,
        }
        for i, fila in enumerate(filas):
            datos.update({f'f-{i}-{k}': v for k, v in fila.items()})
        return self.client.post(reverse('panel:marcador', args=[self.p.pk]), datos)

    def test_requiere_sesion(self):
        self.client.logout()
        self.assertEqual(self.client.get(self.url).status_code, 302)

    def test_pantalla_lista_a_los_jugadores_de_los_dos_equipos(self):
        r = self.client.get(self.url)
        for jugador in (self.a1, self.a2, self.b1):
            self.assertContains(r, f'name="a-j{jugador.id}"')
        self.assertContains(r, 'Titular')

    def test_guarda_titulares_y_suplentes(self):
        self.assertEqual(self.guardar(a1='titular', a2='suplente', b1='titular').status_code, 302)
        filas = {a.jugador_id: a.titular for a in self.p.alineacion.all()}
        self.assertEqual(filas, {self.a1.id: True, self.a2.id: False, self.b1.id: True})

    def test_actualiza_y_quita(self):
        self.guardar(a1='titular', a2='suplente', b1='titular')
        self.guardar(a1='suplente')
        self.assertEqual(list(self.p.alineacion.values_list('jugador_id', 'titular')), [(self.a1.id, False)])

    def test_no_quita_a_quien_tiene_incidencias(self):
        self.guardar(a1='titular')
        self.p.detalle = {'goles_a': 1, 'goles_b': 0, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.a1.id}]}
        self.p.save()
        r = self.guardar()  # nadie convocado
        self.assertContains(r, 'No se puede quitar a Uno')
        self.assertEqual(self.p.alineacion.count(), 1)

    def test_tambien_en_voley(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Grupo A', tipo='grupo')
        va, vb = crear_equipo(voley, 5, 'mixto'), crear_equipo(voley, 6, 'mixto')
        j = Jugador.objects.create(equipo=va, nombre='Voleibolista', dorsal=4)
        p = Partido.objects.create(fase_grupo=fase, equipo_a=va, equipo_b=vb, fecha_hora=timezone.now())
        url = reverse('panel:alineacion', args=[p.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.post(url, {f'a-j{j.id}': 'titular'}).status_code, 302)
        self.assertEqual(list(p.alineacion.values_list('jugador_id', 'titular')), [(j.id, True)])

    def test_ficha_del_partido_enlaza_la_alineacion(self):
        self.assertContains(self.client.get(reverse('admin:torneo_partido_change', args=[self.p.pk])), self.url)

    # -- el marcador elige al jugador de esa alineación
    def test_marcador_ofrece_la_alineacion_y_guarda_el_id_del_jugador(self):
        self.guardar(a1='titular', b1='suplente')
        r = self.client.get(reverse('panel:marcador', args=[self.p.pk]))
        self.assertContains(r, '>A · 9 Uno</option>')
        self.assertContains(r, '>B · 7 Tres</option>')
        self.assertNotContains(r, 'Dos</option>')  # no convocado
        r = self.marcador([{'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.a1.id}])
        self.assertEqual(r.status_code, 302)
        self.p.refresh_from_db()
        self.assertEqual(self.p.detalle['incidencias'][0]['jugador'], self.a1.id)

    def test_marcador_rechaza_jugador_del_otro_equipo(self):
        self.guardar(a1='titular', b1='titular')
        r = self.marcador([{'equipo': 'B', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.a1.id}])
        self.assertContains(r, 'Ese jugador es del otro equipo.')

    def test_marcador_rechaza_jugador_no_convocado(self):
        self.guardar(a1='titular')
        r = self.marcador([{'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.a2.id}])
        self.assertEqual(r.status_code, 200)
        self.p.refresh_from_db()
        self.assertEqual(self.p.detalle['incidencias'], [])

    def test_marcador_avisa_si_falta_la_alineacion(self):
        self.assertContains(self.client.get(reverse('panel:marcador', args=[self.p.pk])), 'registra primero la')
