// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import type { Fase } from '../api'
import { clasifican } from './clasifican.ts'

const fase = (tipo: Fase['tipo'], deporte: Fase['deporte'] = 'futbol'): Fase =>
  ({ id: 1, disciplina: 1, deporte, genero: 'masculino', nombre: tipo, tipo })

test('en fútbol pasan los dos primeros de cada grupo', () => {
  assert.equal(clasifican('futbol', [fase('grupo'), fase('eliminatoria')]), 2)
})

test('en vóley, que juega todos contra todos, pasan los cuatro', () => {
  assert.equal(clasifican('voley', [fase('grupo', 'voley'), fase('eliminatoria', 'voley')]), 4)
})

test('sin eliminatoria no pasa ninguno', () => {
  assert.equal(clasifican('futbol', [fase('grupo')]), 0)
  assert.equal(clasifican('futbol', []), 0)
})
