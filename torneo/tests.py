from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from . import detalle as dj
from .models import Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido

# Ejemplos tal como los definió Jair.
FUTBOL = {
    'goles_a': 2, 'goles_b': 1,
    'incidencias': [
        {'equipo': 'A', 'tipo': 'GOL', 'minuto': 14, 'jugador': 'Carlos Pérez'},
        {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 45, 'jugador': 'Luis Gómez'},
        {'equipo': 'A', 'tipo': 'GOL', 'minuto': 89, 'jugador': 'Juan Silva'},
    ],
}
VOLEY = {
    'set_actual': 3, 'sets_a': 2, 'sets_b': 1,
    'parciales': [
        {'set': 1, 'puntos_a': 25, 'puntos_b': 19},
        {'set': 2, 'puntos_a': 23, 'puntos_b': 25},
        {'set': 3, 'puntos_a': 15, 'puntos_b': 11},
    ],
}
WALKOVER = {'walkover': 'B', 'notas_arbitro': 'El equipo A no llegó a la hora programada.'}  # gana B


class DetalleTests(SimpleTestCase):
    def test_ejemplos_de_jair_son_validos(self):
        for tipo, d in (('futbol', FUTBOL), ('voley', VOLEY)):
            dj.validar_detalle(tipo, d)
            dj.validar_detalle(tipo, WALKOVER)

    def test_plantillas_son_validas(self):
        for tipo in dj.PLANTILLAS:
            dj.validar_detalle(tipo, dj.plantilla(tipo))

    def test_rechaza_formas_equivocadas(self):
        malos = [
            ('futbol', {**FUTBOL, 'goles_a': '2'}),
            ('futbol', {**FUTBOL, 'goles_a': True}),
            ('futbol', {**FUTBOL, 'goles_a': -1}),
            ('futbol', {'goles_a': 1, 'goles_b': 0}),  # faltan incidencias
            ('futbol', {**FUTBOL, 'golez_a': 1}),  # clave de más
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'C', 'tipo': 'GOL', 'minuto': 1}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'PATADA', 'minuto': 1}]}),
            ('voley', {**VOLEY, 'set_actual': 0}),
            ('voley', {**VOLEY, 'parciales': [VOLEY['parciales'][0]] * 2}),  # set repetido
            ('voley', {**VOLEY, 'sets_a': 3}),  # más sets completos que parciales
            ('voley', {**VOLEY, 'sets_a': 0}),  # faltan dos sets completos
            ('futbol', {'walkover': 'C'}),
            ('futbol', {'walkover': 'B', 'extra': 1}),
            ('futbol', []),
        ]
        for tipo, d in malos:
            with self.subTest(d=d), self.assertRaises(ValidationError):
                dj.validar_detalle(tipo, d)

    def test_lado_ganador(self):
        self.assertEqual(dj.lado_ganador('futbol', FUTBOL), 'A')
        self.assertEqual(dj.lado_ganador('voley', VOLEY), 'A')
        self.assertIsNone(dj.lado_ganador('futbol', {**FUTBOL, 'goles_b': 2}))
        # walkover = lado que gana
        self.assertEqual(dj.lado_ganador('futbol', WALKOVER), 'B')
        self.assertEqual(dj.lado_ganador('futbol', {'walkover': 'A'}), 'A')

    def test_voley_con_set_en_juego(self):
        en_juego = {**VOLEY, 'sets_a': 1, 'sets_b': 1}  # set 3 aún no cuenta
        dj.validar_detalle('voley', en_juego)
        self.assertIsNone(dj.lado_ganador('voley', en_juego))

    def test_incidencias_nuevas(self):
        d = {**FUTBOL, 'incidencias': [
            {'equipo': 'A', 'tipo': 'AUTOGOL', 'minuto': 3}, {'equipo': 'B', 'tipo': 'PENAL', 'minuto': 7},
        ]}
        dj.validar_detalle('futbol', d)


def crear_equipo(disciplina, n, genero='masculino'):
    return Equipo.objects.create(
        disciplina=disciplina,
        genero=genero,
        ciclo=Ciclo.objects.get_or_create(nombre=f'Ciclo {n}', numero_orden=n)[0],
        pais=Pais.objects.get_or_create(nombre=f'País {n}')[0],
    )


class EquipoJugadorTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.a = crear_equipo(self.futbol, 1)

    def test_pais_puede_tener_masculino_y_femenino(self):
        Equipo.objects.create(disciplina=self.futbol, genero='femenino', pais=self.a.pais, ciclo=self.a.ciclo)

    def test_un_equipo_por_pais_y_categoria(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Equipo.objects.create(
                disciplina=self.futbol, genero='masculino', pais=self.a.pais,
                ciclo=Ciclo.objects.create(nombre='Otro', numero_orden=9),
            )

    def test_un_equipo_por_ciclo_y_categoria(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Equipo.objects.create(
                disciplina=self.futbol, genero='masculino', ciclo=self.a.ciclo, pais=Pais.objects.create(nombre='Otro'),
            )

    def test_jugador_toma_ciclo_del_equipo(self):
        j = Jugador.objects.create(equipo=self.a, nombre='Uno')
        self.assertEqual(j.ciclo, self.a.ciclo)

    def test_jugador_con_otro_ciclo_rechazado(self):
        otro = Ciclo.objects.create(nombre='Otro', numero_orden=9)
        with self.assertRaises(ValidationError):
            Jugador.objects.create(equipo=self.a, ciclo=otro, nombre='Uno')

    def test_dni_codigo_opcionales_y_vacio_es_null(self):
        j1 = Jugador.objects.create(equipo=self.a, nombre='Uno', dni='', codigo='')
        j2 = Jugador.objects.create(equipo=self.a, nombre='Dos')
        self.assertIsNone(j1.dni)
        self.assertIsNone(j2.codigo)

    def test_dni_ocho_digitos(self):
        j = Jugador(equipo=self.a, ciclo=self.a.ciclo, nombre='Uno', dni='123')
        with self.assertRaises(ValidationError):
            j.full_clean()

    def test_dni_y_codigo_unicos_por_equipo(self):
        Jugador.objects.create(equipo=self.a, nombre='Uno', dni='12345678', codigo='C1')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.create(equipo=self.a, nombre='Dos', dni='12345678')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.create(equipo=self.a, nombre='Tres', codigo='C1')

    def test_dorsal_unico_por_equipo_pero_null_repetible(self):
        Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=10)
        Jugador.objects.create(equipo=self.a, nombre='Sin 1')
        Jugador.objects.create(equipo=self.a, nombre='Sin 2')
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.create(equipo=self.a, nombre='Dos', dorsal=10)


class PartidoTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a = crear_equipo(self.futbol, 1)
        self.b = crear_equipo(self.futbol, 2)

    def partido(self, **kwargs):
        datos = dict(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        return Partido(**{**datos, **kwargs})

    # -- restricciones en la base de datos (bulk_create se salta save/clean)
    def test_bd_rechaza_partido_contra_si_mismo(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Partido.objects.bulk_create([self.partido(equipo_b=self.a)])

    def test_bd_rechaza_ganador_ajeno(self):
        tercero = crear_equipo(self.futbol, 3)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Partido.objects.bulk_create([self.partido(ganador=tercero, estado='finalizado')])

    # -- reglas del modelo
    def test_detalle_vacio_se_llena_con_plantilla(self):
        p = self.partido()
        p.save()
        self.assertEqual(p.detalle, dj.plantilla('futbol'))

    def test_equipo_de_otra_categoria_rechazado(self):
        femenino = crear_equipo(self.futbol, 4, genero='femenino')
        with self.assertRaises(ValidationError):
            self.partido(equipo_b=femenino).full_clean()

    def test_equipo_de_otra_disciplina_rechazado(self):
        ajeno = crear_equipo(self.voley, 5)
        with self.assertRaises(ValidationError):
            self.partido(equipo_b=ajeno).full_clean()

    def test_save_rechaza_detalle_invalido(self):
        with self.assertRaises(ValidationError):
            self.partido(detalle={'goles_a': 'x'}).save()

    def test_ganador_solo_si_finalizado(self):
        with self.assertRaises(ValidationError):
            self.partido(ganador=self.a, estado='en_vivo').save()

    def test_finalizado_completa_ganador_desde_el_detalle(self):
        p = self.partido(estado='finalizado', detalle=FUTBOL)
        p.save()
        self.assertEqual(p.ganador, self.a)

    def test_empate_finalizado_queda_sin_ganador(self):
        p = self.partido(estado='finalizado', detalle={**FUTBOL, 'goles_b': 2})
        p.save()
        self.assertIsNone(p.ganador)

    def test_empate_admite_ganador_por_penales(self):
        p = self.partido(estado='finalizado', detalle={**FUTBOL, 'goles_b': 2}, ganador=self.b)
        p.save()
        self.assertEqual(p.ganador, self.b)

    def test_ganador_no_puede_contradecir_el_resultado(self):
        with self.assertRaises(ValidationError):
            self.partido(estado='finalizado', detalle=FUTBOL, ganador=self.b).save()

    def test_walkover_gana_el_indicado(self):
        p = self.partido(estado='finalizado', detalle=WALKOVER)  # gana B
        p.save()
        self.assertEqual(p.ganador, self.b)

    def test_walkover_solo_finalizado(self):
        with self.assertRaises(ValidationError):
            self.partido(estado='programado', detalle=WALKOVER).save()

    def test_walkover_ganador_contradictorio(self):
        with self.assertRaises(ValidationError):
            self.partido(estado='finalizado', detalle=WALKOVER, ganador=self.a).save()


from django.contrib.auth import get_user_model  # noqa: E402
from django.urls import reverse  # noqa: E402


class MarcadorAdminTests(TestCase):
    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', password='x'))
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')

    def nuevo(self, disciplina, **kw):
        fase = FaseGrupo.objects.create(disciplina=disciplina, genero='masculino', nombre='Grupo A', tipo='grupo')
        p = Partido.objects.create(
            fase_grupo=fase, equipo_a=crear_equipo(disciplina, 1), equipo_b=crear_equipo(disciplina, 2),
            fecha_hora=timezone.now(), **kw,
        )
        return p, reverse('admin:torneo_partido_marcador', args=[p.pk])

    def datos(self, estado='en_vivo', cabecera=None, filas=(), **general):
        d = {'g-estado': estado, 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': '', **general}
        d.update({f'd-{k}': v for k, v in (cabecera or {}).items()})
        d.update({'f-TOTAL_FORMS': len(filas), 'f-INITIAL_FORMS': 0, 'f-MIN_NUM_FORMS': 0, 'f-MAX_NUM_FORMS': 1000})
        for i, fila in enumerate(filas):
            d.update({f'f-{i}-{k}': v for k, v in fila.items()})
        return d

    def test_pantalla_carga_para_cada_deporte(self):
        for disciplina in (self.futbol, self.voley):
            _, url = self.nuevo(disciplina)
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, disciplina)
            Partido.objects.all().delete()
            FaseGrupo.objects.all().delete()
            Equipo.objects.all().delete()

    def test_requiere_staff(self):
        _, url = self.nuevo(self.futbol)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_futbol_guarda_detalle_y_ordena_incidencias(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 2, 'goles_b': 1},
            filas=[
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 89, 'jugador': 'Juan Silva'},
                {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 45, 'jugador': ''},
            ],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['goles_a'], 2)
        self.assertEqual([i['minuto'] for i in p.detalle['incidencias']], [45, 89])
        self.assertNotIn('jugador', p.detalle['incidencias'][0])  # vacío no se guarda

    def test_finalizar_completa_ganador(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('finalizado', {'goles_a': 0, 'goles_b': 3}))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_b)

    def test_empate_con_desempate_explicito(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('finalizado', {'goles_a': 1, 'goles_b': 1}, **{'g-desempate': 'A'}))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_a)

    def test_resultado_cambia_y_ganador_se_recalcula(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('finalizado', {'goles_a': 2, 'goles_b': 0}))
        self.client.post(url, self.datos('finalizado', {'goles_a': 0, 'goles_b': 2}))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_b)

    def test_walkover(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos('finalizado', **{'g-walkover': 'B', 'g-notas_arbitro': 'A no llegó.'}))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle, {'walkover': 'B', 'notas_arbitro': 'A no llegó.'})
        self.assertEqual(p.ganador, p.equipo_b)

    def test_walkover_en_partido_no_finalizado_muestra_error(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos('en_vivo', **{'g-walkover': 'A'}))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'walkover solo se registra')

    def test_voley_set_imposible_muestra_error_sin_guardar(self):
        p, url = self.nuevo(self.voley)  # fase de grupo: sets a 20
        r = self.client.post(url, self.datos(filas=[{'set': 1, 'puntos_a': 25, 'puntos_b': 10}]))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'no es posible')
        p.refresh_from_db()
        self.assertEqual(p.detalle['parciales'], [])

    def test_voley_calcula_sets_desde_parciales_y_set_en_juego_no_cuenta(self):
        p, url = self.nuevo(self.voley)
        r = self.client.post(url, self.datos(
            filas=[{'set': 2, 'puntos_a': 7, 'puntos_b': 9}, {'set': 1, 'puntos_a': 20, 'puntos_b': 10}],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual([x['set'] for x in p.detalle['parciales']], [1, 2])
        self.assertEqual((p.detalle['sets_a'], p.detalle['sets_b'], p.detalle['set_actual']), (1, 0, 2))

    def test_voley_finalizado_gana_con_dos_sets(self):
        p, url = self.nuevo(self.voley)
        self.client.post(url, self.datos('finalizado', filas=[
            {'set': 1, 'puntos_a': 18, 'puntos_b': 20}, {'set': 2, 'puntos_a': 17, 'puntos_b': 20},
        ]))
        p.refresh_from_db()
        self.assertEqual(p.ganador, p.equipo_b)
        self.assertEqual((p.detalle['sets_b'], p.detalle['set_actual']), (2, 2))

    def test_voley_no_finaliza_sin_ganador(self):
        p, url = self.nuevo(self.voley)
        r = self.client.post(url, self.datos('finalizado', filas=[{'set': 1, 'puntos_a': 20, 'puntos_b': 10}]))
        self.assertContains(r, 'no termina hasta que un equipo gane 2 sets')

    def test_filas_vacias_tal_como_las_envia_el_navegador_se_ignoran(self):
        p, url = self.nuevo(self.futbol)
        html = self.client.get(url).content.decode()
        # lo que un navegador enviaría por defecto: la primera opción de cada select
        for campo in ('equipo', 'tipo'):
            select = html[html.index(f'name="f-0-{campo}"'):]
            self.assertIn('value=""', select[:select.index('</select>')].split('<option')[1])
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 1, 'goles_b': 0},
            filas=[{'equipo': '', 'tipo': '', 'minuto': '', 'jugador': ''}] * 2,
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [])

    def test_la_pantalla_muestra_valores_guardados(self):
        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos(cabecera={'goles_a': 4, 'goles_b': 2},
                                         filas=[{'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': 'Zoe'}]))
        self.assertContains(self.client.get(url), 'value="Zoe"')

    def test_ficha_del_partido_en_admin_carga(self):
        p, _ = self.nuevo(self.futbol)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_change', args=[p.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_add')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_changelist')).status_code, 200)


class ReglasVoleyTests(SimpleTestCase):
    def test_set_posible(self):
        from .reglas import set_posible
        for a, b in [(20, 10), (20, 18), (21, 19), (30, 28), (19, 19), (21, 20), (0, 0), (20, 0)]:
            self.assertTrue(set_posible(a, b, 20), (a, b))
        for a, b in [(25, 10), (22, 19), (21, 10), (23, 20)]:
            self.assertFalse(set_posible(a, b, 20), (a, b))

    def test_objetivos_por_fase(self):
        from .reglas import resumen_voley
        grupo = [{'set': 1, 'puntos_a': 20, 'puntos_b': 18}, {'set': 2, 'puntos_a': 12, 'puntos_b': 20},
                 {'set': 3, 'puntos_a': 15, 'puntos_b': 13}]
        r = resumen_voley(grupo, 'grupo')
        self.assertEqual((r['sets_a'], r['sets_b'], r['set_actual'], r['terminado']), (2, 1, 3, True))
        with self.assertRaises(ValidationError):  # en eliminatoria el set 1 va a 25
            resumen_voley(grupo, 'eliminatoria')

    def test_sets_a_25_en_eliminatoria_y_tercero_a_15(self):
        from .reglas import resumen_voley
        r = resumen_voley([
            {'set': 1, 'puntos_a': 25, 'puntos_b': 23}, {'set': 2, 'puntos_a': 20, 'puntos_b': 25},
            {'set': 3, 'puntos_a': 9, 'puntos_b': 11},
        ], 'eliminatoria')
        self.assertEqual((r['sets_a'], r['sets_b'], r['terminado']), (1, 1, False))
        self.assertEqual(r['set_actual'], 3)

    def test_rechaza_sets_de_mas_o_en_desorden(self):
        from .reglas import resumen_voley
        malos = [
            [{'set': 1, 'puntos_a': 20, 'puntos_b': 0}, {'set': 2, 'puntos_a': 20, 'puntos_b': 0},
             {'set': 3, 'puntos_a': 1, 'puntos_b': 0}],  # ya estaba decidido
            [{'set': 2, 'puntos_a': 20, 'puntos_b': 0}],  # falta el set 1
            [{'set': 1, 'puntos_a': 10, 'puntos_b': 9}, {'set': 2, 'puntos_a': 0, 'puntos_b': 0}],  # set 1 sin terminar
        ]
        for parciales in malos:
            with self.subTest(parciales=parciales), self.assertRaises(ValidationError):
                resumen_voley(parciales, 'grupo')


class ReglasPartidoTests(TestCase):
    def test_futbol_eliminatoria_exige_ganador_por_penales(self):
        futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        a, b = crear_equipo(futbol, 1, 'femenino'), crear_equipo(futbol, 2, 'femenino')
        empate = {'goles_a': 1, 'goles_b': 1, 'incidencias': []}

        def partido(fase, **kw):
            return Partido(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(),
                           estado='finalizado', detalle=empate, **kw)
        final = FaseGrupo.objects.create(disciplina=futbol, genero='femenino', nombre='Final', tipo='eliminatoria')
        grupo = FaseGrupo.objects.create(disciplina=futbol, genero='femenino', nombre='Grupo', tipo='grupo')
        with self.assertRaises(ValidationError):
            partido(final).save()
        partido(final, ganador=b).save()  # ganó por penales
        partido(grupo).save()  # en grupos el empate vale


    def test_voley_detalle_debe_coincidir_con_parciales(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Grupo', tipo='grupo')
        a, b = crear_equipo(voley, 1, 'mixto'), crear_equipo(voley, 2, 'mixto')
        d = {'set_actual': 2, 'sets_a': 1, 'sets_b': 0, 'parciales': [{'set': 1, 'puntos_a': 20, 'puntos_b': 5}]}
        Partido(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), detalle=d).save()
        with self.assertRaises(ValidationError):
            Partido(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(),
                    detalle={**d, 'sets_a': 0}).save()

class PosicionesTests(TestCase):
    def setUp(self):
        from .posiciones import posiciones
        self.posiciones = posiciones
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.eq = {letra: crear_equipo(self.futbol, i) for i, letra in enumerate('ABCD', start=1)}
        self.letra = {e.id: letra for letra, e in self.eq.items()}

    def jugar(self, x, y, gx, gy, estado='finalizado'):
        d = {'goles_a': gx, 'goles_b': gy, 'incidencias': []}
        return Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.eq[x], equipo_b=self.eq[y],
            fecha_hora=timezone.now(), estado=estado, detalle=d,
        )

    def filas(self):
        return {self.letra[f['equipo'].id]: f for f in self.posiciones(self.fase)}

    def orden(self):
        return [self.letra[f['equipo'].id] for f in self.posiciones(self.fase)]

    def test_puntos_3_1_0_y_orden(self):
        self.jugar('A', 'B', 2, 0)   # A gana
        self.jugar('C', 'D', 1, 1)   # empate
        f = self.filas()
        self.assertEqual([f[k]['pts'] for k in 'ABCD'], [3, 0, 1, 1])
        self.assertEqual((f['A']['gf'], f['A']['gc'], f['A']['dg']), (2, 0, 2))
        self.assertEqual((f['A']['g'], f['B']['p'], f['C']['e']), (1, 1, 1))
        self.assertEqual(self.orden()[0], 'A')
        self.assertEqual(self.orden()[-1], 'B')

    def test_solo_cuentan_finalizados_pero_todos_aparecen(self):
        self.jugar('A', 'B', 5, 0, estado='en_vivo')
        filas = self.posiciones(self.fase)
        self.assertEqual(len(filas), 2)
        self.assertEqual({f['pj'] for f in filas}, {0})

    def test_desempate_diferencia_de_goles_primero(self):
        self.jugar('A', 'C', 1, 0)   # A: 3 pts, dg +1
        self.jugar('B', 'D', 3, 0)   # B: 3 pts, dg +3
        self.assertEqual(self.orden()[:2], ['B', 'A'])

    def test_enfrentamiento_directo_antes_que_goles_a_favor(self):
        # A y B: 3 pts y dg 0; B tiene más goles a favor, pero A le ganó directo.
        self.jugar('A', 'B', 1, 0)
        self.jugar('C', 'A', 1, 0)
        self.jugar('B', 'D', 4, 3)
        self.jugar('D', 'C', 2, 0)
        f = self.filas()
        self.assertEqual((f['A']['pts'], f['A']['dg']), (f['B']['pts'], f['B']['dg']))
        self.assertGreater(f['B']['gf'], f['A']['gf'])
        self.assertEqual(self.orden(), ['D', 'A', 'B', 'C'])
        self.assertFalse(any(x['empate_pendiente'] for x in f.values()))

    def test_goles_a_favor_si_los_directos_empatan(self):
        self.jugar('A', 'B', 1, 1)
        self.jugar('A', 'C', 3, 3)
        self.jugar('B', 'D', 2, 2)
        # A y B: 2 pts, dg 0, directo empatado; A tiene más goles a favor. C y D: 1 pt, dg 0, C más goles.
        self.assertEqual(self.orden(), ['A', 'B', 'C', 'D'])
        self.assertFalse(any(x['empate_pendiente'] for x in self.filas().values()))

    def test_empate_total_se_marca_pendiente(self):
        self.jugar('A', 'B', 1, 1)
        self.assertTrue(all(f['empate_pendiente'] for f in self.posiciones(self.fase)))

    def test_walkover_cuenta_3_0(self):
        Partido.objects.create(
            fase_grupo=self.fase, equipo_a=self.eq['A'], equipo_b=self.eq['B'], fecha_hora=timezone.now(),
            estado='finalizado', detalle={'walkover': 'B'},
        )
        f = self.filas()
        self.assertEqual((f['B']['pts'], f['B']['gf'], f['A']['gc'], f['A']['pts']), (3, 3, 3, 0))

    def test_solo_fases_de_grupo(self):
        from .posiciones import SinTabla
        final = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        with self.assertRaises(SinTabla):
            self.posiciones(final)

    def test_voley_puntos_2_0_y_desempate_por_sets(self):
        voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')
        fase = FaseGrupo.objects.create(disciplina=voley, genero='mixto', nombre='Todos', tipo='grupo')
        x, y, z = (crear_equipo(voley, i, 'mixto') for i in (11, 12, 13))

        def set_(n, a, b):
            return {'set': n, 'puntos_a': a, 'puntos_b': b}

        def partido(a, b, parciales, sa, sb):
            Partido.objects.create(
                fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now(), estado='finalizado',
                detalle={'set_actual': sa + sb, 'sets_a': sa, 'sets_b': sb, 'parciales': parciales},
            )
        partido(x, y, [set_(1, 20, 10), set_(2, 20, 15)], 2, 0)
        partido(y, z, [set_(1, 20, 18), set_(2, 15, 20), set_(3, 15, 10)], 2, 1)
        partido(x, z, [set_(1, 18, 20), set_(2, 20, 12), set_(3, 12, 15)], 1, 2)
        filas = {f['equipo'].id: f for f in self.posiciones(fase)}
        self.assertEqual({f['pts'] for f in filas.values()}, {2})      # una victoria cada uno
        self.assertEqual((filas[x.id]['ds'], filas[z.id]['ds'], filas[y.id]['ds']), (1, 0, -1))
        self.assertEqual([f['equipo'].id for f in self.posiciones(fase)], [x.id, z.id, y.id])


class CargarDemoTests(TestCase):
    def test_carga_datos_validos_y_no_pisa_una_base_con_datos(self):
        from io import StringIO

        from django.core.management import call_command
        from django.core.management.base import CommandError

        call_command('cargar_demo', stdout=StringIO())
        self.assertEqual(Partido.objects.count(), 21)
        for p in Partido.objects.select_related('fase_grupo__disciplina', 'equipo_a', 'equipo_b'):
            p.full_clean()  # todo el material de demo cumple las reglas del modelo
        with self.assertRaises(CommandError):
            call_command('cargar_demo', stdout=StringIO())
