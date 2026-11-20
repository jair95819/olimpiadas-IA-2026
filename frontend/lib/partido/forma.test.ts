// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Equipo, Fase, Partido } from '../api'
import { rachaDe } from './forma.ts'

let contador = 0
const equipo = (nombre: string): Equipo => ({
  id: ++contador, disciplina: 1, genero: 'masculino',
  pais: { id: contador, nombre, bandera_url: '', abreviatura: '' }, ciclo: { id: contador, nombre: `${contador}.º ciclo`, numero_orden: contador },
})
const fase: Fase = { id: 1, disciplina: 1, deporte: 'futbol', genero: 'masculino', nombre: 'Grupo A', tipo: 'grupo' }
const [yo, a, b, c, d] = ['Perú', 'Chile', 'España', 'Japón', 'Brasil'].map(equipo)

let id = 0
// `dia` ordena los partidos en el tiempo (noviembre de 2026).
const partido = (x: Equipo | null, y: Equipo | null, dia: number, estado: Partido['estado'], ganador: Equipo | null = null): Partido =>
  ({
    id: ++id, fase_grupo: fase, equipo_a: x, equipo_b: y, ganador: ganador?.id ?? null,
    fecha_hora: new Date(Date.UTC(2026, 10, dia, 15)).toISOString(), sede: '', estado, detalle: {},
  }) as unknown as Partido

test('gana, empata o pierde, del más antiguo al más reciente', () => {
  const partidos = [
    partido(yo, a, 3, 'finalizado', a), // perdió
    partido(b, yo, 1, 'finalizado', yo), // ganó (de visita)
    partido(yo, c, 2, 'finalizado'), // empató: terminado sin ganador
  ]
  assert.deepEqual(rachaDe(yo.id, partidos).map((r) => r.resultado), ['G', 'E', 'P'])
})

test('solo los últimos 3: se descartan los más antiguos', () => {
  const partidos = [1, 2, 3, 4, 5].map((dia) => partido(yo, a, dia, 'finalizado', yo))
  partidos[0] = partido(yo, a, 0, 'finalizado', a) // el más antiguo, perdido: no debe aparecer
  const racha = rachaDe(yo.id, partidos)
  assert.equal(racha.length, 3)
  assert.deepEqual(racha.map((r) => r.partido.fecha_hora), partidos.slice(-3).map((p) => p.fecha_hora))
})

test('solo cuentan los partidos terminados, no los programados ni en vivo', () => {
  const partidos = [partido(yo, a, 1, 'finalizado', yo), partido(yo, b, 2, 'en_vivo'), partido(yo, c, 3, 'programado')]
  assert.deepEqual(rachaDe(yo.id, partidos).map((r) => r.resultado), ['G'])
})

test('con antesDe, un partido muestra cómo llegaba el equipo y no cómo terminó', () => {
  const partidos = [
    partido(yo, a, 1, 'finalizado', yo),
    partido(yo, b, 2, 'finalizado', b),
    partido(yo, c, 3, 'finalizado', yo), // este es el partido que se está viendo
    partido(yo, d, 4, 'finalizado', yo), // posterior
  ]
  const racha = rachaDe(yo.id, partidos, { antesDe: partidos[2].fecha_hora })
  assert.deepEqual(racha.map((r) => r.resultado), ['G', 'P'])
})

test('ignora los partidos de otros equipos y los que tienen equipos por definir', () => {
  const partidos = [partido(a, b, 1, 'finalizado', a), partido(yo, null, 2, 'programado'), partido(null, null, 3, 'programado')]
  assert.deepEqual(rachaDe(yo.id, partidos), [])
})

test('trae el rival de cada partido', () => {
  const [r] = rachaDe(yo.id, [partido(a, yo, 1, 'finalizado', yo)])
  assert.equal(r.rival?.pais.nombre, 'Chile')
})

test('un empate sin ganador de un partido ya terminado cuenta como empate también para el rival', () => {
  const p = partido(yo, a, 1, 'finalizado')
  assert.equal(rachaDe(a.id, [p])[0].resultado, 'E')
})

test('definido por penales: gana quien pasa aunque el marcador esté empatado', () => {
  const p = partido(yo, a, 1, 'finalizado', a) // 1-1, gana Chile por penales
  assert.equal(rachaDe(yo.id, [p])[0].resultado, 'P')
  assert.equal(rachaDe(a.id, [p])[0].resultado, 'G')
})
