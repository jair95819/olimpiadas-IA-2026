import type { Detalle, DetalleFutbol, DetalleVoley, DetalleWalkover, Partido } from './api'

export function esWalkover(d: Detalle): d is DetalleWalkover {
  return 'walkover' in d
}

export interface Resumen {
  a: number | null
  b: number | null
  /** Texto corto bajo el marcador: "Set 2", "W.O." */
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
      return { a: v.sets_a, b: v.sets_b, nota: enVivo ? `Set ${v.set_actual}` : undefined }
    }
  }
}
