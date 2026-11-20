import type { Deporte, Fase } from '../api'

// Cuántos de cada grupo pasan a la eliminatoria (la franja verde de la tabla): en fútbol, los dos primeros de cada grupo y en vóley, que juega
// todos contra todos, los cuatro (ver `lib/competicion/llaves.ts`). Sin fase de eliminatoria en la categoría, ninguno.
export const CLASIFICAN: Record<Deporte, number> = { futbol: 2, voley: 4 }

export function clasifican(deporte: Deporte, fasesDeLaCategoria: Fase[]): number {
  return fasesDeLaCategoria.some((f) => f.tipo === 'eliminatoria') ? CLASIFICAN[deporte] : 0
}
