// El cliente de la API de solo lectura del Livescore (`/api/livescore/`): lo piden los componentes de servidor, sin caché.
import type { Disciplina, Equipo, EquipoDetalle, Estadisticas, Fase, Fila, Partido, PartidoDetalle } from './tipos'

const BASE = process.env.API_URL ?? 'http://localhost:8000'

type Filtros = Record<string, string | number | undefined>

function url(ruta: string, filtros: Filtros = {}) {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(filtros)) if (v !== undefined) q.set(k, String(v))
  const query = q.size ? `?${q}` : ''
  return `${BASE}/api/livescore/${ruta}${query}`
}

// 404 es una respuesta normal ("no existe" o "no tiene tabla"): devuelve null.
async function pedir<T>(ruta: string, filtros?: Filtros): Promise<T | null> {
  const r = await fetch(url(ruta, filtros), { cache: 'no-store' })
  if (r.status === 404) return null
  if (!r.ok) throw new Error(`La API respondió ${r.status} en ${ruta}`)
  return r.json()
}

async function lista<T>(ruta: string, filtros?: Filtros): Promise<T[]> {
  return (await pedir<T[]>(ruta, filtros)) ?? []
}

export const api = {
  disciplinas: () => lista<Disciplina>('disciplinas/'),
  fases: (f?: Filtros) => lista<Fase>('fases/', f),
  equipos: (f?: Filtros) => lista<Equipo>('equipos/', f),
  equipo: (id: number) => pedir<EquipoDetalle>(`equipos/${id}/`),
  partidos: (f?: Filtros) => lista<Partido>('partidos/', f),
  partido: (id: string) => pedir<PartidoDetalle>(`partidos/${id}/`),
  estadisticas: (f?: Filtros) => pedir<Estadisticas>('estadisticas/', f),
  posiciones: <T>(faseId: number) => pedir<Fila<T>[]>(`fases/${faseId}/posiciones/`),
}
