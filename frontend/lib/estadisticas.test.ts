// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { tiposDe, tipoPorSlug } from './estadisticas.ts'

test('fútbol: goles, asistencias y las dos tarjetas, en ese orden', () => {
  assert.deepEqual(tiposDe('futbol').map((t) => t.titulo), ['Goles', 'Asistencias', 'Tarjetas Amarillas', 'Tarjetas Rojas'])
})

test('vóley: solo las tarjetas (no hay goles ni asistencias)', () => {
  assert.deepEqual(tiposDe('voley').map((t) => t.slug), ['amarillas', 'rojas'])
})

test('una ruta de otro deporte o inventada no existe', () => {
  assert.equal(tipoPorSlug('goles', 'voley'), undefined)
  assert.equal(tipoPorSlug('arbitros', 'futbol'), undefined)
  assert.equal(tipoPorSlug('rojas', 'voley')?.titulo, 'Tarjetas Rojas')
})
