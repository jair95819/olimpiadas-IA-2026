from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, models, transaction
from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from . import detalle as dj
from .models import Alineacion, Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, MotivoInhabilitacion, Pais, Partido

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
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, 'jugador': 'Carlos Pérez'}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, 'jugador': 0}]}),
            ('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, 'jugador': True}]}),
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

    def test_incidencia_nombra_al_jugador_por_id(self):
        d = {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'jugador': 7}, {'equipo': 'B', 'tipo': 'ROJA', 'minuto': 9}]}
        dj.validar_detalle('futbol', d)
        self.assertEqual(dj.jugadores_en_incidencias(d), {7})
        self.assertEqual(dj.jugadores_en_incidencias(VOLEY), set())
        self.assertEqual(dj.jugadores_en_incidencias(WALKOVER), set())

    def test_cambio_lleva_al_que_sale_y_al_que_entra(self):
        cambio = {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': 4, 'entra': 9}
        dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [cambio]})
        self.assertEqual(dj.jugadores_en_incidencias({**FUTBOL, 'incidencias': [cambio]}), {4, 9})
        malos = [
            {k: v for k, v in cambio.items() if k != 'entra'},  # falta el que entra
            {k: v for k, v in cambio.items() if k != 'jugador'},  # falta el que sale
            {**cambio, 'entra': 4},  # entra el mismo que sale
            {**cambio, 'tipo': 'GOL'},  # solo un cambio lleva «entra»
        ]
        for incidencia in malos:
            with self.subTest(incidencia=incidencia), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [incidencia]})

    def test_incidencias_de_voley(self):
        cuando = {'set': 2, 'puntos_a': 14, 'puntos_b': 12}
        buenas = [
            {'equipo': 'A', 'tipo': 'ROJA', 'jugador': 3, **cuando},
            {'equipo': 'B', 'tipo': 'EXPULSION', 'jugador': 5, **cuando},
            {'equipo': 'B', 'tipo': 'DESCALIFICACION', **cuando},  # anónima
            {'equipo': 'A', 'tipo': 'CAMBIO', 'jugador': 3, 'entra': 8, **cuando},
            {'equipo': 'B', 'tipo': 'TIEMPO', **cuando},
        ]
        dj.validar_detalle('voley', {**VOLEY, 'incidencias': buenas})
        malas = [
            {'equipo': 'A', 'tipo': 'ROJA', 'minuto': 12},  # el «cuándo» de vóley es set y puntos
            {'equipo': 'A', 'tipo': 'GOL', **cuando},  # no existe en vóley
            {'equipo': 'A', 'tipo': 'AMARILLA', **cuando, 'set': 4},  # es al mejor de 3
            {'equipo': 'A', 'tipo': 'AMARILLA', **cuando, 'puntos_a': -1},
            {'equipo': 'B', 'tipo': 'TIEMPO', 'jugador': 5, **cuando},  # el tiempo es del equipo
            {'equipo': 'A', 'tipo': 'CAMBIO', 'jugador': 3, **cuando},  # falta el que entra
        ]
        for incidencia in malas:
            with self.subTest(incidencia=incidencia), self.assertRaises(ValidationError):
                dj.validar_detalle('voley', {**VOLEY, 'incidencias': [incidencia]})
        with self.assertRaises(ValidationError):  # el fútbol no tiene set
            dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 1, **cuando}]})

    def test_voley_exige_la_lista_de_incidencias(self):
        with self.assertRaises(ValidationError):
            dj.validar_detalle('voley', {k: v for k, v in VOLEY.items() if k != 'incidencias'})

    def test_asistencia_solo_en_un_gol_con_goleador_distinto(self):
        gol = {'equipo': 'A', 'tipo': 'GOL', 'minuto': 10, 'jugador': 3}
        dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [{**gol, 'asistencia': 8}]})
        malas = [
            {**gol, 'asistencia': 3},  # el goleador no se asiste a sí mismo
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 10, 'asistencia': 8},  # falta el goleador
            {**gol, 'tipo': 'PENAL', 'asistencia': 8},  # solo el gol de jugada
            {'equipo': 'A', 'tipo': 'AMARILLA', 'minuto': 10, 'jugador': 3, 'asistencia': 8},
            {**gol, 'asistencia': '8'},
            {**gol, 'asistencia': 0},
        ]
        for incidencia in malas:
            with self.subTest(incidencia=incidencia), self.assertRaises(ValidationError):
                dj.validar_detalle('futbol', {**FUTBOL, 'incidencias': [incidencia]})

    def test_quienes_asisten_cuentan_como_jugadores_de_la_incidencia(self):
        d = {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'jugador': 7, 'asistencia': 9}]}
        self.assertEqual(dj.jugadores_en_incidencias(d), {7, 9})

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

    def test_la_abreviatura_del_pais_es_opcional_y_se_guarda_en_mayusculas(self):
        pais = Pais.objects.create(nombre='Chile')
        self.assertEqual(pais.abreviatura, '')  # opcional: a mano
        pais.abreviatura = ' chi '
        pais.save()
        pais.refresh_from_db()
        self.assertEqual(pais.abreviatura, 'CHI')
        self.assertEqual(Pais.objects.create(nombre='Perú', abreviatura='per').abreviatura, 'PER')

    def test_el_admin_deja_llenar_la_abreviatura_desde_la_lista(self):
        from django.contrib import admin

        modelo = admin.site._registry[Pais]
        self.assertIn('abreviatura', modelo.list_display)
        self.assertIn('abreviatura', modelo.list_editable)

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

    # -- sede y equipos por definir
    def test_sede_es_opcional_y_se_guarda(self):
        p = self.partido()
        p.save()
        self.assertEqual(p.sede, '')
        p.sede = 'Coliseo'
        p.save()
        p.refresh_from_db()
        self.assertEqual(p.sede, 'Coliseo')

    def test_programado_puede_no_tener_equipos(self):
        p = self.partido(equipo_a=None, equipo_b=None, sede='Cancha principal')
        p.save()  # una final con hora y sede que aún no sabe quién juega
        self.assertFalse(p.tiene_equipos)
        self.assertEqual(p.detalle, dj.plantilla('futbol'))
        self.assertEqual(str(p), 'Por definir vs Por definir · Grupo A · Fútbol masculino')

    def test_programado_con_un_solo_equipo(self):
        p = self.partido(equipo_b=None)
        p.save()
        self.assertEqual(str(p), f'{self.a.pais} vs Por definir · Grupo A · Fútbol masculino')

    def test_no_empieza_ni_termina_sin_los_dos_equipos(self):
        for estado in ('en_vivo', 'finalizado'):
            for faltante in ('equipo_a', 'equipo_b'):
                with self.subTest(estado=estado, faltante=faltante), self.assertRaises(ValidationError) as e:
                    self.partido(estado=estado, **{faltante: None}).save()
                self.assertIn('estado', e.exception.message_dict)

    def test_ganador_sin_equipos_rechazado(self):
        with self.assertRaises(ValidationError):
            self.partido(equipo_a=None, equipo_b=None, estado='finalizado', ganador=self.a, detalle=WALKOVER).save()

    def test_incidencia_con_jugador_exige_el_equipo(self):
        d = {**FUTBOL, 'incidencias': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 3, 'jugador': 1}]}
        with self.assertRaises(ValidationError):
            self.partido(equipo_a=None, equipo_b=None, detalle=d).save()

    def test_bd_admite_equipos_nulos_pero_no_equipos_iguales(self):
        Partido.objects.bulk_create([self.partido(equipo_a=None, equipo_b=None)])  # NULL no viola «equipos distintos»
        with self.assertRaises(IntegrityError), transaction.atomic():
            Partido.objects.bulk_create([self.partido(equipo_b=self.a)])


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
        return p, reverse('panel:marcador', args=[p.pk])

    def datos(self, estado='en_vivo', cabecera=None, filas=(), incidencias=(), **general):
        d = {'g-estado': estado, 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': '', **general}
        d.update({f'd-{k}': v for k, v in (cabecera or {}).items()})
        d.update({'f-TOTAL_FORMS': len(filas), 'f-INITIAL_FORMS': 0, 'f-MIN_NUM_FORMS': 0, 'f-MAX_NUM_FORMS': 1000})
        for i, fila in enumerate(filas):
            d.update({f'f-{i}-{k}': v for k, v in fila.items()})
        # vóley: segunda lista (incidencias), vacía salvo que se pase `incidencias`
        d.update({'i-TOTAL_FORMS': len(incidencias), 'i-INITIAL_FORMS': 0, 'i-MIN_NUM_FORMS': 0, 'i-MAX_NUM_FORMS': 1000})
        for i, fila in enumerate(incidencias):
            d.update({f'i-{i}-{k}': v for k, v in fila.items()})
        return d

    def test_pantalla_carga_para_cada_deporte(self):
        for disciplina in (self.futbol, self.voley):
            _, url = self.nuevo(disciplina)
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, disciplina)
            Partido.objects.all().delete()
            FaseGrupo.objects.all().delete()
            Equipo.objects.all().delete()

    def test_requiere_sesion(self):
        _, url = self.nuevo(self.futbol)
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_futbol_guarda_detalle_y_ordena_incidencias(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 2, 'goles_b': 1},
            filas=[
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 29, 'jugador': ''},
                {'equipo': 'B', 'tipo': 'AMARILLA', 'minuto': 12, 'jugador': ''},
            ],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['goles_a'], 2)
        self.assertEqual([i['minuto'] for i in p.detalle['incidencias']], [12, 29])
        self.assertNotIn('jugador', p.detalle['incidencias'][0])  # sin jugador no se guarda la clave

    def test_futbol_guarda_el_adicional_y_ordena_despues_del_minuto_15(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 2, 'goles_b': 0},
            filas=[
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15, 'adicional': 2, 'jugador': ''},
                {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15, 'adicional': '', 'jugador': ''},
            ],
        ))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15},
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 15, 'adicional': 2},
        ])

    def test_el_adicional_solo_pasado_el_15_o_el_30(self):
        p, url = self.nuevo(self.futbol)
        r = self.client.post(url, self.datos(
            cabecera={'goles_a': 1, 'goles_b': 0}, filas=[{'equipo': 'A', 'tipo': 'GOL', 'minuto': 10, 'adicional': 2, 'jugador': ''}],
        ))
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, 'tiempo adicional')
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [])

    def test_guardar_la_edicion_completa_conserva_el_reloj(self):
        from . import reloj

        inicio = timezone.now() - timedelta(minutes=5)
        p, url = self.nuevo(self.futbol, estado='en_vivo', detalle={**dj.plantilla('futbol'), 'reloj': reloj.nuevo(inicio)})
        r = self.client.post(url, self.datos('en_vivo', {'goles_a': 1, 'goles_b': 0}))
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['reloj'], reloj.nuevo(inicio))  # tal cual: el reloj no se edita aquí

    def test_el_estado_elegido_a_mano_ajusta_el_reloj(self):
        from . import reloj

        p, url = self.nuevo(self.futbol)
        self.client.post(url, self.datos('en_vivo', {'goles_a': 0, 'goles_b': 0}))
        p.refresh_from_db()
        self.assertEqual(reloj.periodo(p.detalle['reloj']), 'primer_tiempo')  # en vivo sin reloj: empieza a correr
        self.client.post(url, self.datos('finalizado', {'goles_a': 1, 'goles_b': 0}))
        p.refresh_from_db()
        self.assertEqual(reloj.periodo(p.detalle['reloj']), 'terminado')
        self.client.post(url, self.datos('programado', {'goles_a': 0, 'goles_b': 0}))
        p.refresh_from_db()
        self.assertNotIn('reloj', p.detalle)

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
                                         filas=[{'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': ''}]))
        self.assertContains(self.client.get(url), 'name="f-0-minuto" value="5"')

    def test_partido_sin_equipos_no_abre_marcador_ni_alineacion(self):
        fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Final', tipo='eliminatoria')
        p = Partido.objects.create(fase_grupo=fase, equipo_a=None, equipo_b=None, fecha_hora=timezone.now(), sede='Cancha principal')
        ficha = reverse('admin:torneo_partido_change', args=[p.pk])
        pagina = self.client.get(ficha)
        self.assertEqual(pagina.status_code, 200)
        self.assertContains(pagina, 'define los dos equipos primero')
        self.assertContains(pagina, 'Cancha principal')
        for nombre in ('panel:marcador', 'panel:alineacion'):
            r = self.client.get(reverse(nombre, args=[p.pk]), follow=True)
            self.assertRedirects(r, reverse('panel:mesa'))
            self.assertContains(r, 'Define los dos equipos del partido')
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_changelist')).status_code, 200)

    def test_ficha_del_partido_en_admin_carga(self):
        p, _ = self.nuevo(self.futbol)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_change', args=[p.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_add')).status_code, 200)
        self.assertEqual(self.client.get(reverse('admin:torneo_partido_changelist')).status_code, 200)


class InhabilitacionPorMesaTests(TestCase):
    def setUp(self):
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.a = crear_equipo(self.futbol, 1)
        self.j = Jugador.objects.create(equipo=self.a, nombre='Uno', dorsal=9)

    def test_un_jugador_normal_esta_disponible(self):
        self.assertTrue(self.j.disponible)
        self.assertEqual(self.j.inhabilitacion, '')

    def test_inhabilitar_por_mesa_guarda_motivo_y_momento(self):
        self.j.inhabilitar_por_mesa('roja')
        self.j.refresh_from_db()
        self.assertTrue(self.j.inhabilitado_por_mesa)
        self.assertEqual(self.j.motivo_inhabilitacion, 'roja')
        self.assertIsNotNone(self.j.inhabilitado_desde)
        self.assertFalse(self.j.disponible)
        self.assertEqual(self.j.inhabilitacion, 'Jugador inhabilitado por la Mesa (Tarjeta roja)')

    def test_los_motivos_son_los_conocidos(self):
        self.assertEqual(
            [valor for valor, _ in MotivoInhabilitacion.choices], ['lesion', 'roja', 'expulsion', 'descalificacion'],
        )

    def test_un_motivo_que_no_existe_se_rechaza(self):
        with self.assertRaises(ValidationError):
            self.j.inhabilitar_por_mesa('capricho')
        with self.assertRaises(ValidationError):
            self.j.inhabilitar_por_mesa('')
        self.assertFalse(Jugador.objects.get(pk=self.j.pk).inhabilitado_por_mesa)

    def test_no_se_inhabilita_dos_veces(self):
        self.j.inhabilitar_por_mesa('roja')
        with self.assertRaises(ValidationError):
            self.j.inhabilitar_por_mesa('lesion')
        self.assertEqual(self.j.motivo_inhabilitacion, 'roja')

    def test_retirar_la_deja_como_nueva(self):
        self.j.inhabilitar_por_mesa('roja')
        self.j.retirar_inhabilitacion()
        self.j.refresh_from_db()
        self.assertFalse(self.j.inhabilitado_por_mesa)
        self.assertEqual(self.j.motivo_inhabilitacion, '')
        self.assertIsNone(self.j.inhabilitado_desde)
        self.assertTrue(self.j.disponible)

    def test_no_se_retira_lo_que_no_hay(self):
        with self.assertRaises(ValidationError):
            self.j.retirar_inhabilitacion()

    def test_es_independiente_de_lo_que_marca_el_capitan(self):
        self.j.habilitado = False
        self.j.save()
        self.assertEqual(self.j.inhabilitacion, 'Jugador inhabilitado por su capitán')
        self.j.inhabilitar_por_mesa('lesion')
        self.assertIn('por la Mesa', self.j.inhabilitacion)  # la de la Mesa manda
        self.j.retirar_inhabilitacion()
        self.assertFalse(self.j.disponible)  # el capitán lo sigue teniendo fuera

    def test_la_base_exige_motivo_si_esta_inhabilitado_y_prohibe_motivo_si_no(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.filter(pk=self.j.pk).update(inhabilitado_por_mesa=True)  # sin motivo
        with self.assertRaises(IntegrityError), transaction.atomic():
            Jugador.objects.filter(pk=self.j.pk).update(motivo_inhabilitacion='roja')  # motivo sin inhabilitación

    def test_no_entra_a_una_alineacion_nueva_pero_el_ya_convocado_sigue(self):
        fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        b = crear_equipo(self.futbol, 2)
        partido = Partido.objects.create(fase_grupo=fase, equipo_a=self.a, equipo_b=b, fecha_hora=timezone.now())
        otro = Jugador.objects.create(equipo=self.a, nombre='Dos', dorsal=10)
        Alineacion.objects.create(partido=partido, jugador=otro)  # ya convocado
        self.j.inhabilitar_por_mesa('roja')
        otro.inhabilitar_por_mesa('roja')
        with self.assertRaises(ValidationError) as e:
            Alineacion.objects.create(partido=partido, jugador=self.j)
        self.assertIn('Jugador inhabilitado por la Mesa (Tarjeta roja)', str(e.exception))
        self.assertEqual(partido.alineacion.count(), 1)  # el ya convocado sigue en la lista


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


class IncidenciasAdminTests(TestCase):
    """Cambios en fútbol e incidencias de vóley desde la pantalla de marcador."""

    def setUp(self):
        self.client.force_login(get_user_model().objects.create_superuser('admin', password='x'))
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.voley = Disciplina.objects.create(nombre='Vóley', tipo='voley')

    def partido(self, disciplina, genero):
        fase = FaseGrupo.objects.create(disciplina=disciplina, genero=genero, nombre='Grupo A', tipo='grupo')
        a, b = crear_equipo(disciplina, 1, genero), crear_equipo(disciplina, 2, genero)
        jugadores = {n: Jugador.objects.create(equipo=e, nombre=nombre, dorsal=d)
                     for n, e, nombre, d in (('a1', a, 'Uno', 1), ('a2', a, 'Dos', 7), ('b1', b, 'Tres', 1))}
        p = Partido.objects.create(fase_grupo=fase, equipo_a=a, equipo_b=b, fecha_hora=timezone.now())
        for n, titular in (('a1', True), ('a2', False), ('b1', True)):
            Alineacion.objects.create(partido=p, jugador=jugadores[n], titular=titular)
        return p, jugadores, reverse('panel:marcador', args=[p.pk])

    def enviar(self, url, listas, estado='en_vivo', **cabecera):
        """listas: {prefijo: [filas]}"""
        datos = {'g-estado': estado, 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': ''}
        datos.update({f'd-{k}': v for k, v in cabecera.items()})
        for prefijo in ('f', 'i'):
            filas = listas.get(prefijo, [])
            datos.update({f'{prefijo}-TOTAL_FORMS': len(filas), f'{prefijo}-INITIAL_FORMS': 0,
                          f'{prefijo}-MIN_NUM_FORMS': 0, f'{prefijo}-MAX_NUM_FORMS': 1000})
            for i, fila in enumerate(filas):
                datos.update({f'{prefijo}-{i}-{k}': v for k, v in fila.items()})
        return self.client.post(url, datos)

    # -- fútbol: cambios
    def test_futbol_guarda_un_cambio_con_los_dos_jugadores(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['a2'].id}]},
                        goles_a=0, goles_b=0)
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [
            {'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['a2'].id},
        ])
        html = self.client.get(url).content.decode()  # al volver a abrir la pantalla, el cambio sigue ahí
        self.assertIn(f'<option value="{j["a2"].id}" selected>', html)

    def test_cambio_sin_el_que_entra_da_error_en_la_fila(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': ''}]},
                        goles_a=0, goles_b=0)
        self.assertContains(r, 'Un cambio necesita al que sale')

    def test_solo_un_cambio_lleva_el_que_entra(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['a2'].id}]},
                        goles_a=1, goles_b=0)
        self.assertContains(r, 'Solo un cambio lleva jugador que entra.')

    def test_el_que_entra_debe_ser_del_equipo_de_la_incidencia(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20, 'jugador': j['a1'].id, 'entra': j['b1'].id}]},
                        goles_a=0, goles_b=0)
        self.assertContains(r, 'Ese jugador es del otro equipo.')

    # -- fútbol: asistencia en un gol
    def test_futbol_guarda_la_asistencia_de_un_gol(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a2'].id}]},
                        goles_a=1, goles_b=0)
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a2'].id},
        ])
        self.assertIn(f'<option value="{j["a2"].id}" selected>', self.client.get(url).content.decode())

    def test_asistencia_solo_en_un_gol(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        r = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'AMARILLA', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a2'].id}]},
                        goles_a=0, goles_b=0)
        self.assertContains(r, 'Solo un gol lleva asistencia.')

    def test_asistencia_pide_al_goleador_y_que_sea_otro_jugador(self):
        p, j, url = self.partido(self.futbol, 'masculino')
        sin_goleador = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': '', 'asistencia': j['a2'].id}]},
                                   goles_a=1, goles_b=0)
        self.assertContains(sin_goleador, 'necesita al goleador')
        mismo = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['a1'].id}]},
                            goles_a=1, goles_b=0)
        self.assertContains(mismo, 'deben ser distintos')
        del_otro = self.enviar(url, {'f': [{'equipo': 'A', 'tipo': 'GOL', 'minuto': 20, 'jugador': j['a1'].id, 'asistencia': j['b1'].id}]},
                               goles_a=1, goles_b=0)
        self.assertContains(del_otro, 'Ese jugador es del otro equipo.')

    def test_solo_el_futbol_ofrece_la_columna_de_asistencia(self):
        columna = '<th>Asistencia (solo en un gol)</th>'
        _, _, url_futbol = self.partido(self.futbol, 'masculino')
        self.assertContains(self.client.get(url_futbol), columna)
        _, _, url_voley = self.partido(self.voley, 'mixto')
        self.assertNotContains(self.client.get(url_voley), columna)
        self.assertNotContains(self.client.get(url_voley), 'Asistencia')

    # -- vóley: parciales e incidencias en dos listas
    def test_voley_guarda_parciales_e_incidencias_ordenadas(self):
        p, j, url = self.partido(self.voley, 'mixto')
        r = self.enviar(url, {
            'f': [{'set': 1, 'puntos_a': 12, 'puntos_b': 10}],
            'i': [
                {'equipo': 'A', 'tipo': 'CAMBIO', 'set': 1, 'puntos_a': 12, 'puntos_b': 10, 'jugador': j['a1'].id, 'entra': j['a2'].id},
                {'equipo': 'B', 'tipo': 'TIEMPO', 'set': 1, 'puntos_a': 8, 'puntos_b': 5, 'jugador': '', 'entra': ''},
            ],
        })
        self.assertEqual(r.status_code, 302)
        p.refresh_from_db()
        self.assertEqual([i['tipo'] for i in p.detalle['incidencias']], ['TIEMPO', 'CAMBIO'])  # por set y puntos jugados
        self.assertEqual(p.detalle['incidencias'][1]['entra'], j['a2'].id)
        self.assertEqual(p.detalle['parciales'], [{'set': 1, 'puntos_a': 12, 'puntos_b': 10}])

    def test_voley_ofrece_tipos_y_alineacion(self):
        p, j, url = self.partido(self.voley, 'mixto')
        html = self.client.get(url).content.decode()
        for texto in ('Tiempo muerto', 'Expulsión', 'Descalificación', '>A · 7 Dos</option>', 'name="i-0-set"', 'name="f-0-set"'):
            self.assertIn(texto, html)
        self.assertNotIn('>Gol</option>', html)

    def test_voley_tiempo_con_jugador_rechazado(self):
        p, j, url = self.partido(self.voley, 'mixto')
        r = self.enviar(url, {'i': [{'equipo': 'A', 'tipo': 'TIEMPO', 'set': 1, 'puntos_a': 3, 'puntos_b': 2, 'jugador': j['a1'].id, 'entra': ''}]})
        self.assertEqual(r.status_code, 200)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [])

    def test_guardar_el_marcador_de_voley_no_borra_las_incidencias_que_ya_estaban(self):
        p, j, url = self.partido(self.voley, 'mixto')
        incidencia = {'equipo': 'A', 'tipo': 'AMARILLA', 'set': 1, 'puntos_a': 3, 'puntos_b': 2, 'jugador': j['a1'].id}
        p.detalle = {**dj.plantilla('voley'), 'incidencias': [incidencia]}
        p.save()
        html = self.client.get(url).content.decode()
        self.assertIn('name="i-0-set" value="1"', html)  # llega a la pantalla como fila ya existente
        datos = {'g-estado': 'en_vivo', 'g-walkover': '', 'g-notas_arbitro': '', 'g-desempate': '',
                 'f-TOTAL_FORMS': 0, 'f-INITIAL_FORMS': 0, 'f-MIN_NUM_FORMS': 0, 'f-MAX_NUM_FORMS': 1000,
                 'i-TOTAL_FORMS': 1, 'i-INITIAL_FORMS': 1, 'i-MIN_NUM_FORMS': 0, 'i-MAX_NUM_FORMS': 1000,
                 'i-0-equipo': 'A', 'i-0-tipo': 'AMARILLA', 'i-0-set': 1, 'i-0-puntos_a': 3, 'i-0-puntos_b': 2,
                 'i-0-jugador': j['a1'].id, 'i-0-entra': ''}
        self.assertEqual(self.client.post(url, datos).status_code, 302)
        p.refresh_from_db()
        self.assertEqual(p.detalle['incidencias'], [incidencia])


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
        d = {'set_actual': 2, 'sets_a': 1, 'sets_b': 0, 'parciales': [{'set': 1, 'puntos_a': 20, 'puntos_b': 5}], 'incidencias': []}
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

    def test_partido_sin_equipos_no_cuenta_ni_rompe_la_tabla(self):
        self.jugar('A', 'B', 2, 0)
        Partido.objects.create(fase_grupo=self.fase, equipo_a=None, equipo_b=self.eq['C'], fecha_hora=timezone.now())
        self.assertEqual(sorted(self.filas()), ['A', 'B'])  # C aún no aparece: su único partido tiene un equipo por definir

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
                detalle={'set_actual': sa + sb, 'sets_a': sa, 'sets_b': sb, 'parciales': parciales, 'incidencias': []},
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
        self.assertEqual(Partido.objects.count(), 25)
        self.assertEqual(Alineacion.objects.count(), 108)  # dos partidos de fútbol (15 por equipo) y dos de vóley (12)
        for p in Partido.objects.select_related('fase_grupo__disciplina', 'equipo_a', 'equipo_b'):
            p.full_clean()  # todo el material de demo cumple las reglas del modelo
        with self.assertRaises(CommandError):
            call_command('cargar_demo', stdout=StringIO())


class EstadisticasTests(TestCase):
    """Goles, asistencias y tarjetas por jugador, contadas desde las incidencias de los partidos."""

    def setUp(self):
        from .estadisticas import estadisticas
        self.estadisticas = estadisticas
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b = crear_equipo(self.futbol, 1), crear_equipo(self.futbol, 2)
        self.ana = Jugador.objects.create(equipo=self.a, nombre='Ana', dorsal=9)
        self.beto = Jugador.objects.create(equipo=self.a, nombre='Beto', dorsal=10)
        self.carla = Jugador.objects.create(equipo=self.b, nombre='Carla', dorsal=7)

    def gol(self, lado, jugador, minuto=10, tipo='GOL', **extra):
        return {'equipo': lado, 'tipo': tipo, 'minuto': minuto, 'jugador': jugador.id, **extra}

    def nombres(self, tabla, **filtro):
        return [(f['jugador'].nombre, f['total'], f['posicion']) for f in self.estadisticas(**filtro)[tabla]]

    def alinear(self, partido, *jugadores):
        for j in jugadores:
            Alineacion.objects.create(partido=partido, jugador=j)

    def test_goles_cuentan_gol_y_penal_pero_no_autogol_ni_anonimos(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto, self.carla)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('A', self.ana, 5), self.gol('A', self.ana, 30, 'PENAL'), self.gol('B', self.carla, 20),
            self.gol('A', self.beto, 25, 'AUTOGOL'),  # un autogol no es gol de quien lo comete
            {'equipo': 'A', 'tipo': 'GOL', 'minuto': 20},  # anónimo: no suma a nadie
        ]}
        p.save()
        self.assertEqual(self.nombres('goles'), [('Ana', 2, 1), ('Carla', 1, 2)])

    def test_asistencias_solo_de_goles_de_jugada(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('A', self.ana, 5, asistencia=self.beto.id), self.gol('A', self.ana, 9, asistencia=self.beto.id),
            self.gol('A', self.beto, 20, asistencia=self.ana.id),
        ]}
        p.save()
        self.assertEqual(self.nombres('asistencias'), [('Beto', 2, 1), ('Ana', 1, 2)])

    def test_tarjetas_amarillas_y_rojas_por_separado(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto, self.carla)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('A', self.ana, 5, 'AMARILLA'), self.gol('A', self.ana, 25, 'AMARILLA'),
            self.gol('A', self.ana, 26, 'ROJA'), self.gol('B', self.carla, 27, 'AMARILLA'),
        ]}
        p.save()
        self.assertEqual(self.nombres('amarillas'), [('Ana', 2, 1), ('Carla', 1, 2)])
        self.assertEqual(self.nombres('rojas'), [('Ana', 1, 1)])

    def test_empatados_comparten_posicion_y_se_ordenan_por_nombre(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana, self.beto, self.carla)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [
            self.gol('B', self.carla, 1), self.gol('A', self.beto, 2), self.gol('A', self.beto, 3), self.gol('A', self.ana, 4),
            self.gol('B', self.carla, 5),
        ]}
        p.save()
        # Beto y Carla con 2 comparten el 1.º; Ana, con 1, es 3.ª (no 2.ª)
        self.assertEqual(self.nombres('goles'), [('Beto', 2, 1), ('Carla', 2, 1), ('Ana', 1, 3)])

    def test_se_filtra_por_categoria_y_suma_todos_los_partidos_de_ella(self):
        femenino = FaseGrupo.objects.create(disciplina=self.futbol, genero='femenino', nombre='Final', tipo='eliminatoria')
        fa, fb = crear_equipo(self.futbol, 1, 'femenino'), crear_equipo(self.futbol, 2, 'femenino')
        dani = Jugador.objects.create(equipo=fa, nombre='Dani', dorsal=1)
        for fase, equipo_a, equipo_b, jugador, lado in ((self.fase, self.a, self.b, self.ana, 'A'), (self.fase, self.a, self.b, self.ana, 'A'),
                                                       (femenino, fa, fb, dani, 'A')):
            p = Partido.objects.create(fase_grupo=fase, equipo_a=equipo_a, equipo_b=equipo_b, fecha_hora=timezone.now())
            self.alinear(p, jugador)
            p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [self.gol(lado, jugador)]}
            p.save()
        self.assertEqual(self.nombres('goles', disciplina=self.futbol.id, genero='masculino'), [('Ana', 2, 1)])
        self.assertEqual(self.nombres('goles', disciplina=self.futbol.id, genero='femenino'), [('Dani', 1, 1)])
        self.assertEqual({n for n, _, _ in self.nombres('goles')}, {'Ana', 'Dani'})

    def test_walkover_y_partidos_sin_incidencias_no_suman(self):
        Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now(),
                               estado='finalizado', detalle={'walkover': 'A'})
        Partido.objects.create(fase_grupo=self.fase, equipo_a=None, equipo_b=None, fecha_hora=timezone.now())
        self.assertEqual(self.estadisticas(), {'goles': [], 'asistencias': [], 'amarillas': [], 'rojas': []})

    def test_trae_al_jugador_con_su_equipo(self):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=self.b, fecha_hora=timezone.now())
        self.alinear(p, self.ana)
        p.detalle = {'goles_a': 0, 'goles_b': 0, 'incidencias': [self.gol('A', self.ana)]}
        p.save()
        fila = self.estadisticas()['goles'][0]
        self.assertEqual((fila['jugador'], fila['equipo']), (self.ana, self.a))


class ResumenDePlantelTests(TestCase):
    """Partidos jugados, goles y asistencias de cada jugador de un equipo."""

    def setUp(self):
        from .estadisticas import resumen_de_plantel
        self.resumen = resumen_de_plantel
        self.futbol = Disciplina.objects.create(nombre='Fútbol', tipo='futbol')
        self.fase = FaseGrupo.objects.create(disciplina=self.futbol, genero='masculino', nombre='Grupo A', tipo='grupo')
        self.a, self.b, self.c = (crear_equipo(self.futbol, n) for n in (1, 2, 3))
        self.titular = Jugador.objects.create(equipo=self.a, nombre='Titular', dorsal=1)
        self.suplente_que_entra = Jugador.objects.create(equipo=self.a, nombre='Entra', dorsal=2)
        self.suplente_que_no = Jugador.objects.create(equipo=self.a, nombre='Banca', dorsal=3)
        self.sin_convocar = Jugador.objects.create(equipo=self.a, nombre='Libre', dorsal=4)
        self.rival = Jugador.objects.create(equipo=self.b, nombre='Rival', dorsal=1)

    def partido(self, estado='finalizado', rival=None, **detalle):
        p = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.a, equipo_b=rival or self.b, fecha_hora=timezone.now())
        for jugador, titular in ((self.titular, True), (self.suplente_que_entra, False), (self.suplente_que_no, False)):
            Alineacion.objects.create(partido=p, jugador=jugador, titular=titular)
        p.estado, p.detalle = estado, {'goles_a': 0, 'goles_b': 0, 'incidencias': [], **detalle}
        p.save()
        return p

    def datos(self, jugador):
        r = self.resumen(self.a)[jugador.id]
        return r['partidos'], r['goles'], r['asistencias']

    def test_titular_y_suplente_que_entra_juegan_el_suplente_que_no_entra_no(self):
        self.partido(incidencias=[{'equipo': 'A', 'tipo': 'CAMBIO', 'minuto': 20,
                                   'jugador': self.titular.id, 'entra': self.suplente_que_entra.id}])
        self.assertEqual(self.datos(self.titular), (1, 0, 0))
        self.assertEqual(self.datos(self.suplente_que_entra), (1, 0, 0))
        self.assertEqual(self.datos(self.suplente_que_no), (0, 0, 0))
        self.assertEqual(self.datos(self.sin_convocar), (0, 0, 0))

    def test_goles_y_asistencias_se_suman_por_partido(self):
        gol = {'equipo': 'A', 'tipo': 'GOL', 'minuto': 5, 'jugador': self.titular.id, 'asistencia': self.suplente_que_entra.id}
        self.partido(incidencias=[gol, {**gol, 'minuto': 9}, {'equipo': 'A', 'tipo': 'PENAL', 'minuto': 20, 'jugador': self.titular.id}])
        self.partido(incidencias=[{**gol, 'minuto': 3, 'asistencia': self.suplente_que_no.id}])
        self.assertEqual(self.datos(self.titular), (2, 4, 0))  # 2 goles y 1 penal en el primero, 1 gol en el segundo
        self.assertEqual(self.datos(self.suplente_que_entra), (0, 0, 2))  # asistió pero no entró: no jugó
        self.assertEqual(self.datos(self.suplente_que_no), (0, 0, 1))

    def test_un_partido_en_vivo_cuenta_y_uno_programado_no(self):
        self.partido(estado='en_vivo')
        self.partido(estado='programado')
        self.assertEqual(self.datos(self.titular), (1, 0, 0))

    def test_un_walkover_no_cuenta_para_nadie(self):
        p = self.partido()
        p.detalle = {'walkover': 'A'}
        p.save()
        self.assertEqual(self.datos(self.titular), (0, 0, 0))

    def test_cuenta_como_local_y_como_visita_y_no_mezcla_equipos(self):
        self.partido()
        otro = Partido.objects.create(fase_grupo=self.fase, equipo_a=self.c, equipo_b=self.a, fecha_hora=timezone.now())
        Alineacion.objects.create(partido=otro, jugador=self.titular)
        otro.estado = 'en_vivo'
        otro.save()
        self.assertEqual(self.datos(self.titular), (2, 0, 0))
        self.assertNotIn(self.rival.id, self.resumen(self.a))  # solo los jugadores de ese equipo
        self.assertEqual(self.resumen(self.b)[self.rival.id]['partidos'], 0)  # no tiene alineación registrada

