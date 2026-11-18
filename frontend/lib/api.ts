// Tipos de la API pública del Livescore (Django: /api/livescore/) y funciones para pedirla.
// Solo se usa desde el servidor, así que la URL del backend no llega al navegador.

export type Genero = 'masculino' | 'femenino' | 'mixto'
export type Deporte = 'futbol' | 'voley'
export type Estado = 'programado' | 'en_vivo' | 'finalizado'

export interface Pais { id: number; nombre: string; bandera_url: string }
export interface Ciclo { id: number; nombre: string; numero_orden: number }
export interface Disciplina { id: number; nombre: string; tipo: Deporte }
export interface Fase {
  id: number
  disciplina: number
  deporte: Deporte
  genero: Genero
  nombre: string
  tipo: 'grupo' | 'eliminatoria'
}
export interface Equipo { id: number; disciplina: number; genero: Genero; pais: Pais; ciclo: Ciclo }
// Público: la API nunca entrega dni ni código.
export interface Jugador { id: number; nombre: string; dorsal: number | null }
export interface EquipoDetalle extends Equipo { jugadores: Jugador[] }

export interface Incidencia {
  equipo: 'A' | 'B'
  tipo: 'GOL' | 'AUTOGOL' | 'PENAL' | 'AMARILLA' | 'ROJA'
  minuto: number
  jugador?: string
}
export interface DetalleFutbol { goles_a: number; goles_b: number; incidencias: Incidencia[] }
export interface DetalleVoley {
  set_actual: number
  sets_a: number
  sets_b: number
  parciales: { set: number; puntos_a: number; puntos_b: number }[]
}
// `walkover` es el lado que gana.
export interface DetalleWalkover { walkover: 'A' | 'B'; notas_arbitro?: string }
export type Detalle = DetalleFutbol | DetalleVoley | DetalleWalkover

export interface Partido {
  id: number
  fase_grupo: Fase
  equipo_a: Equipo
  equipo_b: Equipo
  ganador: number | null
  fecha_hora: string
  estado: Estado
  detalle: Detalle
}

export interface FilaFutbol {
  pj: number; g: number; e: number; p: number; gf: number; gc: number; dg: number; pts: number
}
export interface FilaVoley {
  pj: number; g: number; p: number; sf: number; sc: number; ds: number; pf: number; pc: number; dp: number; pts: number
}
export type Fila<T> = T & { posicion: number; equipo: Equipo; empate_pendiente: boolean }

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
  partido: (id: string) => pedir<Partido>(`partidos/${id}/`),
  posiciones: <T>(faseId: number) => pedir<Fila<T>[]>(`fases/${faseId}/posiciones/`),
}
