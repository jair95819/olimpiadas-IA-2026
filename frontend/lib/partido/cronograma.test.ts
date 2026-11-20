// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Fase, Partido } from '../api'
import { agruparPorHora } from './cronograma.ts'

const fase = (id: number, nombre: string, tipo: Fase['tipo']): Fase =>
  ({ id, disciplina: 1, deporte: 'futbol', genero: 'masculino', nombre, tipo })
const grupo = fase(1, 'Grupo A', 'grupo')
const semi = fase(2, 'Semifinal', 'eliminatoria')

let id = 0
// Hora de Lima (UTC-5): `lima(21, 15, 30)` es el 21 de noviembre de 2026 a las 15:30 allá.
const lima = (dia: number, h: number, m = 0) => new Date(Date.UTC(2026, 10, dia, h + 5, m)).toISOString()
const partido = (f: Fase, fecha_hora: string, estado: Partido['estado'] = 'programado'): Partido =>
  ({ id: ++id, fase_grupo: f, equipo_a: null, equipo_b: null, ganador: null, fecha_hora, sede: '', estado, detalle: {} }) as unknown as Partido

test('ordena por tiempo aunque lleguen desordenados', () => {
  const tarde = partido(grupo, lima(21, 16))
  const temprano = partido(grupo, lima(21, 9))
  const manana = partido(grupo, lima(22, 8))
  const dias = agruparPorHora([manana, tarde, temprano])
  assert.deepEqual(dias.map((d) => d.franjas.flatMap((f) => f.partidos.map((p) => p.id))), [[temprano.id, tarde.id], [manana.id]])
})

test('los partidos a la misma hora quedan juntos en una franja (en simultáneo)', () => {
  const a = partido(grupo, lima(21, 10))
  const b = partido(semi, lima(21, 10))
  const c = partido(grupo, lima(21, 12))
  const [dia] = agruparPorHora([a, c, b])
  assert.deepEqual(dia.franjas.map((f) => f.partidos.map((p) => p.id)), [[a.id, b.id], [c.id]])
})

test('instantes iguales escritos distinto siguen siendo simultáneos; minutos distintos no', () => {
  const a = partido(grupo, '2026-11-21T15:00:00Z')
  const b = partido(grupo, '2026-11-21T10:00:00-05:00') // las mismas 10:00 de Lima, con otro formato
  const c = partido(grupo, lima(21, 10, 1))
  const [dia] = agruparPorHora([a, b, c])
  assert.deepEqual(dia.franjas.map((f) => f.partidos.length), [2, 1])
})

test('el día se cuenta en hora de Lima: las 23:30 de allá siguen siendo el mismo día', () => {
  const noche = partido(grupo, lima(21, 23, 30)) // ya es 22 en UTC
  const madrugada = partido(grupo, lima(22, 0, 30))
  assert.equal(agruparPorHora([noche, madrugada]).length, 2)
  assert.equal(agruparPorHora([partido(grupo, lima(21, 8)), noche]).length, 1)
})

test('sin partidos no hay días', () => {
  assert.deepEqual(agruparPorHora([]), [])
})

test('en orden descendente (los ya jugados) lo más reciente va primero, también dentro del día', () => {
  const a = partido(grupo, lima(21, 9), 'finalizado')
  const b = partido(grupo, lima(21, 16), 'finalizado')
  const c = partido(grupo, lima(22, 8), 'finalizado')
  const dias = agruparPorHora([a, c, b], 'desc')
  assert.deepEqual(dias.map((d) => d.franjas.flatMap((f) => f.partidos.map((p) => p.id))), [[c.id], [b.id, a.id]])
})
