import type { DetalleVoley, Estado } from '../api'

/** Los sets de un partido de vóley (al mejor de 3). */
export const SETS_MAXIMOS = 3

export interface FilaDeSet {
  set: number
  /** Puntos de cada equipo; null si el set aún no se juega. */
  a: number | null
  b: number | null
  /** El set que se está jugando. */
  actual: boolean
  /** Quién ganó el set, solo en los ya terminados. */
  ganador: 'A' | 'B' | null
}

/** Los puntos por set, siempre con los 3 sets (igual que `tabla_de_sets` en panel/presentacion.py). */
export function tablaDeSets(v: DetalleVoley, estado: Estado): FilaDeSet[] {
  return Array.from({ length: SETS_MAXIMOS }, (_, n) => {
    const set = n + 1
    const parcial = v.parciales.find((x) => x.set === set)
    const terminado = !!parcial && (set < v.set_actual || estado === 'finalizado')
    const a = parcial?.puntos_a ?? null
    const b = parcial?.puntos_b ?? null
    return {
      set, a, b,
      actual: estado === 'en_vivo' && set === v.set_actual,
      ganador: terminado && a !== null && b !== null && a !== b ? (a > b ? 'A' : 'B') : null,
    }
  })
}
