import type { Deporte, Genero, TipoIncidencia } from './api'

const ZONA = 'America/Lima'

export function fechaHora(iso: string) {
  return new Intl.DateTimeFormat('es-PE', {
    weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: ZONA,
  }).format(new Date(iso))
}

export function hora(iso: string) {
  return new Intl.DateTimeFormat('es-PE', { hour: '2-digit', minute: '2-digit', timeZone: ZONA }).format(new Date(iso))
}

/** «sábado 21 de noviembre» */
export function diaLargo(iso: string) {
  return new Intl.DateTimeFormat('es-PE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: ZONA }).format(new Date(iso))
}

/** «sáb 21 nov» */
export function diaCorto(iso: string) {
  return new Intl.DateTimeFormat('es-PE', { weekday: 'short', day: 'numeric', month: 'short', timeZone: ZONA }).format(new Date(iso))
}

export const GENERO: Record<Genero, string> = { masculino: 'Masculino', femenino: 'Femenino', mixto: 'Mixto' }
export const DEPORTE: Record<Deporte, string> = { futbol: 'Fútbol', voley: 'Vóley' }
export const INCIDENCIA: Record<TipoIncidencia, string> = {
  GOL: 'Gol',
  AUTOGOL: 'Autogol',
  PENAL: 'Gol de penal',
  AMARILLA: 'Tarjeta amarilla',
  ROJA: 'Tarjeta roja',
  CAMBIO: 'Cambio',
  EXPULSION: 'Expulsión',
  DESCALIFICACION: 'Descalificación',
  TIEMPO: 'Tiempo muerto',
}
