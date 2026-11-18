import type { Deporte, Genero } from './api'

const ZONA = 'America/Lima'

export function fechaHora(iso: string) {
  return new Intl.DateTimeFormat('es-PE', {
    weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: ZONA,
  }).format(new Date(iso))
}

export function hora(iso: string) {
  return new Intl.DateTimeFormat('es-PE', { hour: '2-digit', minute: '2-digit', timeZone: ZONA }).format(new Date(iso))
}

export const GENERO: Record<Genero, string> = { masculino: 'Masculino', femenino: 'Femenino', mixto: 'Mixto' }
export const DEPORTE: Record<Deporte, string> = { futbol: 'Fútbol', voley: 'Vóley' }
