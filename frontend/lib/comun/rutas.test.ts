// Corre con `npm test` (node --test, sin librerías).
import assert from 'node:assert/strict'
import { test } from 'node:test'
import { rutaCategoria, rutaFase, rutaGrupos, rutaPais } from './rutas.ts'

test('país y deporte', () => {
  assert.equal(rutaPais(5), '/paises/5')
  assert.equal(rutaCategoria(1, 'masculino'), '/categoria/1/masculino/partidos')
})

test('la Fase de Grupos de un deporte', () => {
  assert.equal(rutaGrupos(2, 'mixto'), '/categoria/2/mixto/grupos')
})

test('un grupo lleva a la Fase de Grupos de su deporte', () => {
  assert.equal(rutaFase({ disciplina: 1, genero: 'masculino', tipo: 'grupo' }), '/categoria/1/masculino/grupos')
})

test('semifinal y final llevan a la Eliminatoria de su deporte', () => {
  assert.equal(rutaFase({ disciplina: 2, genero: 'mixto', tipo: 'eliminatoria' }), '/categoria/2/mixto/eliminatoria')
})
