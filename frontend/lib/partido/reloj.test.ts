// Corre con `npm test` (node --test, sin librerías). Debe coincidir con torneo/tests_reloj.py.
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Partido, RelojFutbol } from '../api'
import { estadoReloj, hitosDelReloj, periodoDe, relojEnVivo, textoMinuto, textoReloj } from './reloj.ts'

const T0 = Date.UTC(2026, 10, 18, 17, 0)
const en = (min: number, seg = 0) => T0 + (min * 60 + seg) * 1000
const iso = (ms: number | null) => (ms === null ? null : new Date(ms).toISOString())
const reloj = (r: { inicio_1t?: number | null; fin_1t?: number | null; inicio_2t?: number | null; fin?: number | null; a1?: number; a2?: number } = {}): RelojFutbol => ({
  inicio_1t: iso(r.inicio_1t === undefined ? T0 : r.inicio_1t),
  fin_1t: iso(r.fin_1t ?? null),
  inicio_2t: iso(r.inicio_2t ?? null),
  fin: iso(r.fin ?? null),
  adicional_1t: r.a1 ?? 0,
  adicional_2t: r.a2 ?? 0,
})
const minuto = (r: RelojFutbol, ahora: number) => {
  const e = estadoReloj(r, ahora)
  return [e.minuto, e.adicional]
}

test('sin iniciar no hay reloj', () => {
  assert.equal(periodoDe(null), 'sin_iniciar')
  assert.equal(estadoReloj(undefined, en(5)).texto, '')
  assert.equal(estadoReloj(reloj({ inicio_1t: null }), en(5)).texto, '')
})

test('el primer tiempo cuenta el minuto en juego y pasa a tiempo adicional después del 15', () => {
  const r = reloj()
  assert.deepEqual(minuto(r, en(0)), [1, 0])
  assert.deepEqual(minuto(r, en(7, 30)), [8, 0])
  assert.deepEqual(minuto(r, en(14, 59)), [15, 0])
  assert.deepEqual(minuto(r, en(15)), [15, 1])
  assert.equal(estadoReloj(r, en(16, 30)).texto, '15+01:30')
  assert.equal(estadoReloj(r, en(3)).texto, '03:00')
})

test('el reloj muestra los segundos', () => {
  const r = reloj()
  const casos: [number, number, string][] = [
    [0, 0, '00:00'], [0, 59, '00:59'], [7, 32, '07:32'], [14, 59, '14:59'], [15, 0, '15+00:00'], [15, 5, '15+00:05'], [16, 30, '15+01:30'], [17, 59, '15+02:59'],
  ]
  for (const [m, s, texto] of casos) assert.equal(estadoReloj(r, en(m, s)).texto, texto)
})

test('el segundo tiempo arranca en el 15:00 aunque el primero se haya alargado', () => {
  const r = reloj({ fin_1t: en(16, 40), inicio_2t: en(30) })
  const casos: [number, number, string][] = [[30, 0, '15:00'], [30, 1, '15:01'], [40, 15, '25:15'], [44, 59, '29:59'], [45, 0, '30+00:00'], [46, 20, '30+01:20']]
  for (const [m, s, texto] of casos) assert.equal(estadoReloj(r, en(m, s)).texto, texto)
})

test('a los 07:32 el reloj dice 07:32 y el minuto en juego de las incidencias es el 8', () => {
  const e = estadoReloj(reloj(), en(7, 32))
  assert.deepEqual([e.texto, e.minuto, e.adicional], ['07:32', 8, 0])
  assert.equal(textoReloj(15, 100), '16:40')
})

test('el entretiempo detiene el reloj', () => {
  const r = reloj({ fin_1t: en(15, 30) })
  assert.equal(periodoDe(r), 'entretiempo')
  const e = estadoReloj(r, en(40))
  assert.deepEqual([e.texto, e.minuto, e.adicional], ['Entretiempo', 15, 1])
})

test('el segundo tiempo sigue en el 16 y tiene su propio tiempo adicional', () => {
  const r = reloj({ fin_1t: en(15), inicio_2t: en(20) })
  assert.equal(periodoDe(r), 'segundo_tiempo')
  assert.deepEqual(minuto(r, en(20)), [16, 0])
  assert.deepEqual(minuto(r, en(34, 59)), [30, 0])
  assert.deepEqual(minuto(r, en(35)), [30, 1])
  assert.equal(estadoReloj(r, en(38)).etiqueta, '2T')
})

test('terminado se queda donde se detuvo', () => {
  assert.deepEqual(minuto(reloj({ fin: en(9) }), en(500)), [10, 0]) // terminó en el primer tiempo
  assert.deepEqual(minuto(reloj({ fin_1t: en(15), inicio_2t: en(18), fin: en(33) }), en(500)), [30, 1])
  assert.equal(estadoReloj(reloj({ fin: en(9) }), en(500)).periodo, 'terminado')
})

test('lo anunciado por el árbitro es el del tiempo en que está y no detiene el reloj', () => {
  assert.equal(estadoReloj(reloj({ a1: 3, a2: 5 }), en(16)).anunciado, 3)
  assert.equal(estadoReloj(reloj({ a1: 3, a2: 5 }), en(16)).texto, '15+01:00')
  assert.equal(estadoReloj(reloj({ fin_1t: en(15), inicio_2t: en(18), a1: 3, a2: 5 }), en(19)).anunciado, 5)
})

test('textoMinuto', () => {
  assert.equal(textoMinuto(23), "23'")
  assert.equal(textoMinuto(30, 2), "30+2'")
})

const partido = (estado: Partido['estado'], deporte: 'futbol' | 'voley', detalle: object) =>
  ({ estado, fase_grupo: { deporte }, detalle }) as unknown as Partido

test('solo hay reloj en fútbol en vivo y con reloj', () => {
  const con = { goles_a: 0, goles_b: 0, incidencias: [], reloj: reloj() }
  assert.deepEqual(relojEnVivo(partido('en_vivo', 'futbol', con)), con.reloj)
  assert.equal(relojEnVivo(partido('finalizado', 'futbol', con)), null)
  assert.equal(relojEnVivo(partido('en_vivo', 'futbol', { goles_a: 0, goles_b: 0, incidencias: [] })), null) // anterior al reloj
  assert.equal(relojEnVivo(partido('en_vivo', 'futbol', { walkover: 'A' })), null)
  assert.equal(relojEnVivo(partido('en_vivo', 'voley', { sets_a: 0 })), null)
})

test('los hitos siguen las marcas del reloj (igual que torneo/reloj.py)', () => {
  assert.deepEqual(hitosDelReloj(reloj()).map((h) => h.clave), ['INICIO_1T'])
  const completo = reloj({ fin_1t: en(15, 40), inicio_2t: en(20), fin: en(36) })
  const hitos = hitosDelReloj(completo)
  assert.deepEqual(
    hitos.map((h) => [h.etiqueta, h.texto]),
    [['Inicio del partido', '00:00'], ['Fin del primer tiempo', '15+00:40'], ['Inicio del segundo tiempo', '15:00'], ['Fin del partido', '30+01:00']],
  )
  assert.deepEqual(hitos.map((h) => h.peso), [-1, 1, -1, 1])
  assert.deepEqual(hitosDelReloj(null), [])
  assert.deepEqual(hitosDelReloj(reloj({ inicio_1t: null })), [])
  assert.equal(hitosDelReloj(reloj({ fin: en(9, 30) })).at(-1)?.texto, '09:30') // terminó en el primer tiempo
})
