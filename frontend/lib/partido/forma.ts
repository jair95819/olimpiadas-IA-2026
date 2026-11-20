// Rendimiento de un equipo en sus últimos partidos: ganó, empató o perdió, del más antiguo al más reciente.
// Función pura (no pide nada a la API) para probarla con `npm test`.

import type { Equipo, Partido } from '../api'

export type Resultado = 'G' | 'E' | 'P'
export interface Racha { resultado: Resultado; partido: Partido; rival: Equipo | null }

const instante = (p: Partido) => Date.parse(p.fecha_hora)

/**
 * Los últimos `ultimos` partidos terminados del equipo (3 por defecto), del más antiguo al más reciente.
 * Con `antesDe`, solo cuentan los anteriores a esa fecha: así un partido muestra cómo llegaba cada equipo, no cómo terminó.
 * Gana quien tiene `ganador` (también por penales o walkover); un partido terminado sin ganador es empate.
 */
export function rachaDe(equipoId: number, partidos: Partido[], { antesDe, ultimos = 3 }: { antesDe?: string; ultimos?: number } = {}): Racha[] {
  const limite = antesDe ? Date.parse(antesDe) : Infinity
  return partidos
    .filter((p) => p.estado === 'finalizado' && instante(p) < limite && (p.equipo_a?.id === equipoId || p.equipo_b?.id === equipoId))
    .sort((a, b) => instante(a) - instante(b) || a.id - b.id)
    .slice(-ultimos)
    .map((p) => ({
      resultado: p.ganador === equipoId ? 'G' : p.ganador ? 'P' : 'E',
      partido: p,
      rival: p.equipo_a?.id === equipoId ? p.equipo_b : p.equipo_a,
    }))
}
