import type { Detalle, DetalleFutbol, DetalleVoley, DetalleWalkover, Partido } from '../api'

export function esWalkover(d: Detalle): d is DetalleWalkover {
  return 'walkover' in d
}

export interface Resumen {
  a: number | null
  b: number | null
  /** Texto corto bajo el marcador: «Set 2 · Sets 1 - 0» (vóley en vivo), «W.O.» */
  nota?: string
}

/** El marcador principal de un partido, según su deporte. */
export function resumen(p: Partido): Resumen {
  const d = p.detalle
  if (esWalkover(d)) return { a: null, b: null, nota: 'W.O.' }
  const enVivo = p.estado === 'en_vivo'
  switch (p.fase_grupo.deporte) {
    case 'futbol': {
      const f = d as DetalleFutbol
      return { a: f.goles_a, b: f.goles_b }
    }
    case 'voley': {
      const v = d as DetalleVoley
      if (!enVivo) return { a: v.sets_a, b: v.sets_b }
      // En juego: lo principal son los puntos del set en que van y lo secundario los sets ganados.
      const actual = v.parciales.find((x) => x.set === v.set_actual)
      return { a: actual?.puntos_a ?? 0, b: actual?.puntos_b ?? 0, nota: `Set ${v.set_actual} · Sets ${v.sets_a} - ${v.sets_b}` }
    }
  }
}
