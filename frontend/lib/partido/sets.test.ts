// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { DetalleVoley, Partido } from '../api'
import { resumen } from './marcador.ts'
import { tablaDeSets } from './sets.ts'

const voley = (parciales: [number, number][], sets: [number, number], actual: number): DetalleVoley => ({
  set_actual: actual, sets_a: sets[0], sets_b: sets[1], incidencias: [],
  parciales: parciales.map(([puntos_a, puntos_b], n) => ({ set: n + 1, puntos_a, puntos_b })),
})
const partido = (estado: Partido['estado'], detalle: DetalleVoley) =>
  ({ estado, fase_grupo: { deporte: 'voley' }, detalle }) as unknown as Partido

test('la tabla de puntos por set siempre trae los 3 sets y marca el que se juega y quién ganó los terminados', () => {
  const t = tablaDeSets(voley([[20, 15], [8, 6]], [1, 0], 2), 'en_vivo')
  assert.deepEqual(t.map((f) => [f.set, f.a, f.b]), [[1, 20, 15], [2, 8, 6], [3, null, null]])
  assert.deepEqual(t.map((f) => f.ganador), ['A', null, null])
  assert.deepEqual(t.map((f) => f.actual), [false, true, false])
})

test('terminado, todos los sets jugados tienen ganador y ninguno está en juego', () => {
  const t = tablaDeSets(voley([[20, 15], [18, 20]], [1, 1], 2), 'finalizado')
  assert.deepEqual(t.map((f) => f.ganador), ['A', 'B', null])
  assert.ok(t.every((f) => !f.actual))
})

test('vóley en vivo: lo principal son los puntos del set en juego y lo secundario los sets ganados', () => {
  const r = resumen(partido('en_vivo', voley([[20, 15], [8, 6]], [1, 0], 2)))
  assert.deepEqual([r.a, r.b, r.nota], [8, 6, 'Set 2 · Sets 1 - 0'])
  // recién terminado un set, el siguiente empieza en 0-0
  assert.deepEqual([resumen(partido('en_vivo', voley([[20, 15]], [1, 0], 2))).a, resumen(partido('en_vivo', voley([[20, 15]], [1, 0], 2))).b], [0, 0])
  // sin puntos todavía
  assert.deepEqual([resumen(partido('en_vivo', voley([], [0, 0], 1))).a, resumen(partido('en_vivo', voley([], [0, 0], 1))).nota], [0, 'Set 1 · Sets 0 - 0'])
})

test('vóley terminado: el resultado son los sets ganados', () => {
  const r = resumen(partido('finalizado', voley([[20, 15], [20, 12]], [2, 0], 2)))
  assert.deepEqual([r.a, r.b, r.nota], [2, 0, undefined])
})
