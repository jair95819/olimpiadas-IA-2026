// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Equipo, Fase, Partido } from '../api'
import { etapaActual } from './etapa.ts'

let contador = 0
const equipo = (nombre: string): Equipo => ({
  id: ++contador, disciplina: 1, genero: 'masculino',
  pais: { id: contador, nombre, bandera_url: '', abreviatura: '' }, ciclo: { id: contador, nombre: `${contador}.º ciclo`, numero_orden: contador },
})
const fase = (id: number, nombre: string, tipo: Fase['tipo']): Fase =>
  ({ id, disciplina: 1, deporte: 'futbol', genero: 'masculino', nombre, tipo })

let idPartido = 0
const partido = (f: Fase, a: Equipo, b: Equipo, estado: Partido['estado'], ganador: Equipo | null = null): Partido =>
  ({
    id: ++idPartido, fase_grupo: f, equipo_a: a, equipo_b: b, ganador: ganador?.id ?? null,
    fecha_hora: new Date(2026, 10, 20, 10, idPartido).toISOString(), sede: '', estado, detalle: { goles_a: 0, goles_b: 0, incidencias: [] },
  }) as Partido

const grupoA = fase(1, 'Grupo A', 'grupo')
const grupoB = fase(2, 'Grupo B', 'grupo')
const semi = fase(3, 'Semifinal', 'eliminatoria')
const final = fase(4, 'Final', 'eliminatoria')
const [x, y, z, w] = ['Perú', 'Chile', 'España', 'Japón'].map(equipo)
const fases = [final, grupoB, semi, grupoA] // desordenadas a propósito

test('con partidos de grupo por jugar, la etapa es la fase de grupos y cuenta los jugados', () => {
  const partidos = [partido(grupoA, x, y, 'finalizado', x), partido(grupoA, z, w, 'en_vivo'), partido(grupoB, x, z, 'programado')]
  const e = etapaActual(fases, partidos)
  assert.deepEqual([e.nombre, e.terminada, e.jugados, e.total, e.enVivo], ['Fase de grupos', false, 1, 3, true])
})

test('grupos terminados y semifinales sin programar: la etapa son las semifinales, por programar', () => {
  const partidos = [partido(grupoA, x, y, 'finalizado', x), partido(grupoB, z, w, 'finalizado', z)]
  const e = etapaActual(fases, partidos)
  assert.deepEqual([e.nombre, e.jugados, e.total], ['Semifinales', 0, 0])
})

test('semifinales terminadas y final programada: la etapa es la final', () => {
  const partidos = [partido(grupoA, x, y, 'finalizado', x), partido(semi, x, z, 'finalizado', x), partido(semi, y, w, 'finalizado', y), partido(final, x, y, 'programado')]
  assert.equal(etapaActual(fases, partidos).nombre, 'Final')
})

test('todo terminado: finalizado, con el campeón', () => {
  const partidos = [partido(grupoA, x, y, 'finalizado', x), partido(semi, x, z, 'finalizado', x), partido(final, x, y, 'finalizado', y)]
  const e = etapaActual(fases, partidos)
  assert.equal(e.nombre, 'Finalizado')
  assert.equal(e.terminada, true)
  assert.equal(e.campeon?.pais.nombre, 'Chile')
})

test('un partido único es su propia etapa, con el nombre de la fase', () => {
  const unico = fase(9, 'Partido único', 'eliminatoria')
  assert.equal(etapaActual([unico], [partido(unico, x, y, 'programado')]).nombre, 'Partido único')
  assert.equal(etapaActual([unico], [partido(unico, x, y, 'finalizado', x)]).campeon?.pais.nombre, 'Perú')
})

test('un solo grupo (todos contra todos) conserva el nombre de su fase', () => {
  const todos = fase(7, 'Todos contra todos', 'grupo')
  assert.equal(etapaActual([todos, semi], [partido(todos, x, y, 'programado')]).nombre, 'Todos contra todos')
})

test('el fútbol femenino, con un solo partido llamado «Final», está en la final', () => {
  const unica = fase(10, 'Final', 'eliminatoria')
  assert.equal(etapaActual([unica], [partido(unica, x, y, 'programado')]).nombre, 'Final')
  const e = etapaActual([unica], [partido(unica, x, y, 'finalizado', y)])
  assert.deepEqual([e.nombre, e.campeon?.pais.nombre], ['Finalizado', 'Chile'])
})
