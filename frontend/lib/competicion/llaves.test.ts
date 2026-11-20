// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Equipo, Fase, Genero, Partido } from '../api'
import { armarLlaves, faseActiva, soloFinal, type Tabla } from './llaves.ts'

// --- datos de prueba ---------------------------------------------------------

let contador = 0
const equipo = (nombre: string): Equipo => ({
  id: ++contador, disciplina: 1, genero: 'masculino' as Genero,
  pais: { id: contador, nombre, bandera_url: '', abreviatura: '' }, ciclo: { id: contador, nombre: `${contador}.º ciclo`, numero_orden: contador },
})
const fase = (id: number, nombre: string, tipo: Fase['tipo'], deporte: Fase['deporte'] = 'futbol'): Fase =>
  ({ id, disciplina: 1, deporte, genero: 'masculino', nombre, tipo })

const tabla = (f: Fase, equipos: Equipo[], pendientes: number[] = []): Tabla => ({
  fase: f,
  filas: equipos.map((e, i) => ({ posicion: i + 1, equipo: e, empate_pendiente: pendientes.includes(i + 1) })) as Tabla['filas'],
})

let idPartido = 0
const partido = (f: Fase, a: Equipo | null, b: Equipo | null, estado: Partido['estado'] = 'programado', ganador: Equipo | null = null): Partido =>
  ({
    id: ++idPartido, fase_grupo: f, equipo_a: a, equipo_b: b, ganador: ganador?.id ?? null,
    fecha_hora: new Date(2026, 10, 20, 10, idPartido).toISOString(), sede: '', estado, detalle: { goles_a: 0, goles_b: 0, incidencias: [] },
  }) as Partido

/** Todos contra todos terminado entre los equipos de la fase (gana siempre el primero de cada par). */
const todosContraTodos = (f: Fase, equipos: Equipo[]) =>
  equipos.flatMap((a, i) => equipos.slice(i + 1).map((b) => partido(f, a, b, 'finalizado', a)))

const nombres = (c: { a: { equipo: Equipo | null }; b: { equipo: Equipo | null } }) =>
  [c.a.equipo?.pais.nombre ?? null, c.b.equipo?.pais.nombre ?? null]

// --- fútbol: dos grupos -------------------------------------------------------

const grupoA = fase(1, 'Grupo A', 'grupo')
const grupoB = fase(2, 'Grupo B', 'grupo')
const semi = fase(3, 'Semifinal', 'eliminatoria')
const finalFase = fase(4, 'Final', 'eliminatoria')
const [a1, a2, a3, a4] = ['Brasil', 'Argentina', 'Francia', 'México'].map(equipo)
const [b1, b2, b3, b4] = ['Perú', 'Chile', 'España', 'Japón'].map(equipo)

test('fútbol: 1.º del A vs 2.º del B y 1.º del B vs 2.º del A', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const llaves = armarLlaves('futbol', [tabla(grupoB, [b1, b2, b3, b4]), tabla(grupoA, [a1, a2, a3, a4])], partidos)!
  assert.deepEqual(nombres(llaves.semifinales[0]), ['Brasil', 'Chile'])
  assert.deepEqual(nombres(llaves.semifinales[1]), ['Perú', 'Argentina'])
  assert.equal(llaves.semifinales[0].a.etiqueta, '1.º Grupo A')
  assert.equal(llaves.semifinales[0].b.etiqueta, '2.º Grupo B')
  assert.deepEqual(nombres(llaves.final), [null, null])
})

test('fútbol: un grupo sin terminar deja sus casillas por definir', () => {
  const pendiente = partido(grupoB, b1, b2, 'programado')
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4]).slice(1), pendiente]
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], partidos)!
  assert.deepEqual(nombres(llaves.semifinales[0]), ['Brasil', null]) // 1.º A listo, 2.º B no
  assert.deepEqual(nombres(llaves.semifinales[1]), [null, 'Argentina'])
  assert.equal(llaves.semifinales[0].b.etiqueta, '2.º Grupo B')
})

test('fútbol: faltan partidos por crear aunque los creados estén terminados', () => {
  const pocos = todosContraTodos(grupoA, [a1, a2, a3, a4]).slice(0, 3) // 3 de 6
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], pocos)!
  assert.deepEqual(nombres(llaves.semifinales[0]), [null, null])
})

test('un empate sin resolver deja el puesto abierto', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4], [2]), tabla(grupoB, [b1, b2, b3, b4])], partidos)!
  assert.deepEqual(nombres(llaves.semifinales[0]), ['Brasil', 'Chile'])
  assert.deepEqual(nombres(llaves.semifinales[1]), ['Perú', null]) // el 2.º del A está empatado
})

test('el partido real de semifinal se engancha al cruce, en cualquier orden de equipos', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const real = partido(semi, b2, a1, 'finalizado', a1) // Chile vs Brasil, gana Brasil
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], [...partidos, real])!
  assert.equal(llaves.semifinales[0].partido?.id, real.id)
  assert.equal(llaves.semifinales[1].partido, null)
  assert.deepEqual(nombres(llaves.final), ['Brasil', null]) // el ganador pasa a la final
  assert.deepEqual(llaves.sueltos, [])
})

test('la final real manda sobre los ganadores calculados', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const f = partido(finalFase, a1, b1)
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], [...partidos, f])!
  assert.equal(llaves.final.partido?.id, f.id)
  assert.deepEqual(nombres(llaves.final), ['Brasil', 'Perú'])
})

test('un partido de semifinal que no sigue la regla no se esconde', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const raro = partido(semi, a1, a2) // 1.º y 2.º del mismo grupo
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], [...partidos, raro])!
  assert.deepEqual(llaves.sueltos.map((p) => p.id), [raro.id])
})

test('una semifinal programada sin equipos se engancha a un cruce y deja ver su hora', () => {
  const tablas = [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])]
  const [s1, s2] = [partido(semi, null, null), partido(semi, null, null)]
  const llaves = armarLlaves('futbol', tablas, [s2, s1])! // los grupos aún no terminan: no se sabe quién juega
  assert.deepEqual(llaves.semifinales.map((c) => c.partido?.id), [s1.id, s2.id]) // en orden de hora
  assert.deepEqual(llaves.sueltos, [])
  assert.equal(llaves.semifinales[0].a.etiqueta, '1.º Grupo A') // las casillas siguen diciendo de dónde sale cada equipo
})

test('una semifinal con un solo equipo conocido va al cruce que lo tiene', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const tablas = [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])]
  const mitad = partido(semi, b1, null) // Perú ya sabe que juega, el rival aún no: es la semifinal 2 (1.º B vs 2.º A)
  const llaves = armarLlaves('futbol', tablas, [...partidos, mitad])!
  assert.equal(llaves.semifinales[0].partido, null)
  assert.equal(llaves.semifinales[1].partido?.id, mitad.id)
})

test('con el grupo sin terminar, una semifinal con un equipo confirmado lo muestra en el cruce (no «por definir»)', () => {
  const pendiente = partido(grupoB, b1, b2, 'programado')
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4]).slice(1), pendiente]
  const tablas = [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])]
  const real = partido(semi, b1, null) // Perú ya sabe que juega la semifinal 2 (1.º B vs 2.º A), pero el grupo B no terminó
  const llaves = armarLlaves('futbol', tablas, [...partidos, real])!
  assert.equal(llaves.semifinales[0].partido, null)
  assert.equal(llaves.semifinales[1].partido?.id, real.id) // se engancha al cruce, no queda aparte
  assert.deepEqual(llaves.sueltos, [])
  assert.deepEqual(nombres(llaves.semifinales[1]), ['Perú', 'Argentina'])
  assert.equal(llaves.semifinales[1].a.etiqueta, '1.º Grupo B') // conserva de dónde sale el lugar
})

test('una final programada sin equipos espera a los ganadores de las semifinales', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const tablas = [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])]
  const f = partido(finalFase, null, null)
  const semiYa = partido(semi, b2, a1, 'finalizado', a1)
  const llaves = armarLlaves('futbol', tablas, [...partidos, semiYa, f])!
  assert.equal(llaves.final.partido?.id, f.id) // la final lleva su hora aunque no tenga equipos
  assert.deepEqual(nombres(llaves.final), ['Brasil', null])
  assert.equal(llaves.final.b.etiqueta, 'Ganador semifinal 2')
  assert.equal(llaves.campeon, null)
})

test('fútbol con un solo grupo (o ninguno) no tiene llaves', () => {
  assert.equal(armarLlaves('futbol', [tabla(grupoA, [a1, a2])], []), null)
  assert.equal(armarLlaves('futbol', [], []), null)
})

// --- vóley: todos contra todos -----------------------------------------------

test('vóley: 1.º vs 4.º y 2.º vs 3.º', () => {
  const todos = fase(10, 'Todos contra todos', 'grupo', 'voley')
  const [v1, v2, v3, v4, v5, v6] = ['España', 'Japón', 'Italia', 'Marruecos', 'Perú', 'Chile'].map(equipo)
  const llaves = armarLlaves(
    'voley', [tabla(todos, [v1, v2, v3, v4, v5, v6])], todosContraTodos(todos, [v1, v2, v3, v4, v5, v6]),
  )!
  assert.deepEqual(nombres(llaves.semifinales[0]), ['España', 'Marruecos'])
  assert.deepEqual(nombres(llaves.semifinales[1]), ['Japón', 'Italia'])
  assert.equal(llaves.semifinales[0].a.etiqueta, '1.º lugar')
})

test('vóley: con la tabla a medias todo queda por definir', () => {
  const todos = fase(11, 'Todos contra todos', 'grupo', 'voley')
  const [v1, v2, v3, v4] = ['España', 'Japón', 'Italia', 'Marruecos'].map(equipo)
  const medio = todosContraTodos(todos, [v1, v2, v3, v4]).slice(0, 4)
  const llaves = armarLlaves('voley', [tabla(todos, [v1, v2, v3, v4])], medio)!
  assert.deepEqual(nombres(llaves.semifinales[0]), [null, null])
  assert.equal(llaves.semifinales[1].a.etiqueta, '2.º lugar')
})

test('un partido único (sin grupos) no tiene llaves', () => {
  assert.equal(armarLlaves('futbol', [], [partido(fase(20, 'Final', 'eliminatoria'), a1, a2)]), null)
})

test('el campeón es el ganador de la final, cuando ya terminó', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const tablas = [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])]
  assert.equal(armarLlaves('futbol', tablas, [...partidos, partido(finalFase, a1, b1, 'programado')])!.campeon, null)
  assert.equal(armarLlaves('futbol', tablas, [...partidos, partido(finalFase, a1, b1, 'finalizado', b1)])!.campeon, b1)
})

test('un partido único sin equipos se muestra como final por definir', () => {
  const llaves = soloFinal(partido(fase(30, 'Final', 'eliminatoria'), null, null), 'Final')
  assert.deepEqual(nombres(llaves.final), [null, null])
  assert.equal(llaves.final.a.etiqueta, 'Por definir')
  assert.equal(llaves.campeon, null)
})

test('un partido único se muestra como final, sin semifinales', () => {
  const unico = fase(9, 'Final', 'eliminatoria')
  const llaves = soloFinal(partido(unico, a1, b1, 'finalizado', a1), unico.nombre)
  assert.equal(llaves.semifinales.length, 0)
  assert.equal(llaves.final.titulo, 'Final')
  assert.deepEqual(nombres(llaves.final), ['Brasil', 'Perú'])
  assert.equal(llaves.campeon, a1)
})

// --- tercer puesto (solo fútbol) ----------------------------------------------

const tercerPuesto = fase(5, 'Tercer puesto', 'eliminatoria')

test('fútbol: el tercer puesto enfrenta a los perdedores de las semifinales', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const tablas = [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])]
  const llaves = armarLlaves('futbol', tablas, partidos)!
  assert.ok(llaves.tercero)
  assert.equal(llaves.tercero.titulo, 'Tercer puesto')
  assert.equal(llaves.tercero.a.etiqueta, 'Perdedor semifinal 1')
  assert.equal(llaves.tercero.b.etiqueta, 'Perdedor semifinal 2')
  assert.deepEqual(nombres(llaves.tercero), [null, null])
  assert.equal(llaves.tercero.partido, null)
})

test('fútbol: con las semifinales jugadas, el tercer puesto muestra a los perdedores', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const s1 = partido(semi, a1, b2, 'finalizado', a1) // gana Brasil, pierde Chile
  const s2 = partido(semi, b1, a2, 'finalizado', b1) // gana Perú, pierde Argentina
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], [...partidos, s1, s2])!
  assert.deepEqual(nombres(llaves.tercero!), ['Chile', 'Argentina'])
})

test('fútbol: un partido de tercer puesto registrado manda sobre los perdedores calculados', () => {
  const partidos = [...todosContraTodos(grupoA, [a1, a2, a3, a4]), ...todosContraTodos(grupoB, [b1, b2, b3, b4])]
  const t = partido(tercerPuesto, a3, b3)
  const llaves = armarLlaves('futbol', [tabla(grupoA, [a1, a2, a3, a4]), tabla(grupoB, [b1, b2, b3, b4])], [...partidos, t])!
  assert.equal(llaves.tercero!.partido?.id, t.id)
  assert.deepEqual(nombres(llaves.tercero!), ['Francia', 'España'])
  assert.deepEqual(llaves.sueltos, [])
})

test('vóley: no tiene tercer puesto; un partido de ese nombre no se esconde', () => {
  const vg = fase(6, 'Grupo A', 'grupo', 'voley')
  const eq = [equipo('Perú'), equipo('Chile'), equipo('Brasil'), equipo('Japón')]
  const partidos = todosContraTodos(vg, eq).map((p) => ({ ...p, fase_grupo: vg }))
  const t = partido(fase(7, 'Tercer puesto', 'eliminatoria', 'voley'), null, null)
  const llaves = armarLlaves('voley', [tabla(vg, eq)], [...partidos, t])!
  assert.equal(llaves.tercero, null)
  assert.deepEqual(llaves.sueltos.map((p) => p.id), [t.id])
})

// --- fase que se abre en las llaves del celular ------------------------------

test('faseActiva: la semifinal mientras alguna esté por jugar o sin partido; la final cuando ya terminaron', () => {
  const [a, b, c, d] = ['A', 'B', 'C', 'D'].map(equipo)
  const grupo = fase(100, 'Grupo A', 'grupo', 'voley')
  const semi = fase(101, 'Semifinal', 'eliminatoria', 'voley')
  const tablaVoley = tabla(grupo, [a, b, c, d])
  const jugados = [
    partido(grupo, a, b, 'finalizado', a), partido(grupo, a, c, 'finalizado', a), partido(grupo, a, d, 'finalizado', a),
    partido(grupo, b, c, 'finalizado', b), partido(grupo, b, d, 'finalizado', b), partido(grupo, c, d, 'finalizado', c),
  ]
  const sinPartidos = armarLlaves('voley', [tablaVoley], jugados)!
  assert.equal(faseActiva(sinPartidos), 'semifinal')
  const s1 = partido(semi, a, d, 'finalizado', a)
  const s2 = partido(semi, b, c, 'en_vivo')
  assert.equal(faseActiva(armarLlaves('voley', [tablaVoley], [...jugados, s1, s2])!), 'semifinal')
  const s2fin = partido(semi, b, c, 'finalizado', b)
  assert.equal(faseActiva(armarLlaves('voley', [tablaVoley], [...jugados, s1, s2fin])!), 'final')
})

test('faseActiva: un partido único es solo la final', () => {
  const final = fase(200, 'Final', 'eliminatoria')
  assert.equal(faseActiva(soloFinal(partido(final, equipo('X'), equipo('Y')), 'Final')), 'final')
})
