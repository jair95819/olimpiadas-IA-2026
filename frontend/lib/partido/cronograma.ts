// Partidos en orden de tiempo (el cronograma), juntando los que se juegan a la misma hora (en simultáneo).
// Función pura (no pide nada a la API) para probarla con `npm test`.

import type { Partido } from '../api'

/** Partidos que empiezan en el mismo instante. */
export interface Franja { instante: string; partidos: Partido[] }
/** Las franjas de un mismo día calendario (hora de Lima), de la más temprana a la más tarde. */
export interface Dia { clave: string; instante: string; franjas: Franja[] }

const ZONA = 'America/Lima'
const diaDe = new Intl.DateTimeFormat('en-CA', { timeZone: ZONA, year: 'numeric', month: '2-digit', day: '2-digit' })

const instante = (p: Partido) => Date.parse(p.fecha_hora)
const antes = (a: Partido, b: Partido) => instante(a) - instante(b) || a.id - b.id

/**
 * Agrupa por día y, dentro de cada día, por hora exacta: «mismo tiempo» es el mismo instante, no la misma hora aproximada.
 * `asc` va de lo más próximo a lo más lejano (los que vienen); `desc` al revés (los ya jugados, lo más reciente primero).
 */
export function agruparPorHora(partidos: Partido[], orden: 'asc' | 'desc' = 'asc'): Dia[] {
  const dias: Dia[] = []
  const ordenados = [...partidos].sort(antes)
  for (const p of orden === 'asc' ? ordenados : ordenados.reverse()) {
    const clave = diaDe.format(new Date(p.fecha_hora))
    let dia = dias.at(-1)
    if (dia?.clave !== clave) {
      dia = { clave, instante: p.fecha_hora, franjas: [] }
      dias.push(dia)
    }
    const franja = dia.franjas.at(-1)
    if (franja && Date.parse(franja.instante) === instante(p)) franja.partidos.push(p)
    else dia.franjas.push({ instante: p.fecha_hora, partidos: [p] })
  }
  return dias
}
