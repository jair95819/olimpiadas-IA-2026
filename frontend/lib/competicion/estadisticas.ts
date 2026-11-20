// Las tablas de estadísticas de una categoría y a qué deportes aplican. Función pura para probarla con `npm test`.
// Goles y asistencias son del fútbol; las tarjetas existen también en el vóley (amonestación y penalización).

import type { Deporte, Estadisticas } from '../api'

export interface TipoEstadistica {
  /** Clave en la respuesta de la API y último tramo de la ruta (`/estadisticas/goles`). */
  slug: keyof Estadisticas
  titulo: string
  /** Encabezado de la columna con el total. */
  columna: string
  vacio: string
  deportes: Deporte[]
}

export const TIPOS: TipoEstadistica[] = [
  { slug: 'goles', titulo: 'Goles', columna: 'Goles', vacio: 'Aún no hay goles registrados.', deportes: ['futbol'] },
  { slug: 'asistencias', titulo: 'Asistencias', columna: 'Asist.', vacio: 'Aún no hay asistencias registradas.', deportes: ['futbol'] },
  { slug: 'amarillas', titulo: 'Tarjetas Amarillas', columna: 'Amarillas', vacio: 'Aún no hay tarjetas amarillas.', deportes: ['futbol', 'voley'] },
  { slug: 'rojas', titulo: 'Tarjetas Rojas', columna: 'Rojas', vacio: 'Aún no hay tarjetas rojas.', deportes: ['futbol', 'voley'] },
]

/** Las tablas que tiene un deporte, en el orden de las pestañas. */
export const tiposDe = (deporte: Deporte) => TIPOS.filter((t) => t.deportes.includes(deporte))

export const tipoPorSlug = (slug: string, deporte: Deporte) => tiposDe(deporte).find((t) => t.slug === slug)
