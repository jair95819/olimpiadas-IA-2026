// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { buscarJugador, hayAlineacion, marcasPorJugador, momento, momentoCorto, orden } from './alineacion.ts'
import type { AlineacionEquipo, Incidencia } from './api'

const alineacion: AlineacionEquipo = {
  titulares: [{ id: 1, nombre: 'Uno', dorsal: 9 }, { id: 2, nombre: 'Dos', dorsal: null }],
  suplentes: [{ id: 3, nombre: 'Tres', dorsal: 14 }],
}
const vacia: AlineacionEquipo = { titulares: [], suplentes: [] }

test('agrupa las incidencias por jugador en orden de minuto y deja fuera las anónimas', () => {
  const incidencias: Incidencia[] = [
    { equipo: 'A', tipo: 'GOL', minuto: 80, jugador: 1 },
    { equipo: 'A', tipo: 'AMARILLA', minuto: 12, jugador: 1 },
    { equipo: 'B', tipo: 'ROJA', minuto: 30 },
    { equipo: 'A', tipo: 'GOL', minuto: 55, jugador: 3 },
  ]
  const porJugador = marcasPorJugador(incidencias)
  assert.deepEqual(porJugador.get(1)?.map((m) => [m.incidencia.tipo, orden(m.incidencia)]), [['AMARILLA', 12], ['GOL', 80]])
  assert.deepEqual(porJugador.get(3)?.map((m) => m.incidencia.tipo), ['GOL'])
  assert.equal(porJugador.size, 2)
})

test('no altera el arreglo de incidencias que recibe', () => {
  const incidencias: Incidencia[] = [
    { equipo: 'A', tipo: 'GOL', minuto: 80, jugador: 1 },
    { equipo: 'A', tipo: 'GOL', minuto: 12, jugador: 1 },
  ]
  marcasPorJugador(incidencias)
  assert.deepEqual(incidencias.map(orden), [80, 12])
})

test('un cambio cuenta para el que sale y para el que entra, y dice cuál es cada uno', () => {
  const cambio: Incidencia = { equipo: 'A', tipo: 'CAMBIO', minuto: 60, jugador: 1, entra: 3 }
  const porJugador = marcasPorJugador([cambio, { equipo: 'A', tipo: 'GOL', minuto: 75, jugador: 3 }])
  assert.deepEqual(porJugador.get(1)?.map((m) => [m.incidencia.tipo, m.entra]), [['CAMBIO', false]])
  assert.deepEqual(porJugador.get(3)?.map((m) => [m.incidencia.tipo, m.entra]), [['CAMBIO', true], ['GOL', false]])
})

test('en vóley se ordena por set y por puntos jugados, no por minuto', () => {
  const incidencias: Incidencia[] = [
    { equipo: 'A', tipo: 'AMARILLA', set: 2, puntos_a: 3, puntos_b: 1, jugador: 1 },
    { equipo: 'A', tipo: 'ROJA', set: 1, puntos_a: 20, puntos_b: 18, jugador: 1 },
    { equipo: 'A', tipo: 'EXPULSION', set: 1, puntos_a: 9, puntos_b: 4, jugador: 1 },
  ]
  assert.deepEqual(marcasPorJugador(incidencias).get(1)?.map((m) => m.incidencia.tipo), ['EXPULSION', 'ROJA', 'AMARILLA'])
})

test('el momento se escribe según el deporte', () => {
  const gol: Incidencia = { equipo: 'A', tipo: 'GOL', minuto: 14 }
  const tarjeta: Incidencia = { equipo: 'B', tipo: 'AMARILLA', set: 2, puntos_a: 14, puntos_b: 12 }
  assert.equal(momentoCorto(gol), "14'")
  assert.equal(momentoCorto(tarjeta), 'S2')
  assert.deepEqual(momento(gol), { principal: "14'" })
  assert.deepEqual(momento(tarjeta), { principal: 'Set 2', detalle: '14-12' })
})

test('busca al jugador entre titulares y suplentes', () => {
  assert.equal(buscarJugador(alineacion, 2)?.nombre, 'Dos')
  assert.equal(buscarJugador(alineacion, 3)?.nombre, 'Tres')
  assert.equal(buscarJugador(alineacion, 99), undefined)
  assert.equal(buscarJugador(alineacion, undefined), undefined)
})

test('una alineación sin nadie no cuenta como registrada', () => {
  assert.equal(hayAlineacion(vacia), false)
  assert.equal(hayAlineacion({ ...vacia, suplentes: alineacion.suplentes }), true)
})
