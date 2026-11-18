import type { AlineacionEquipo, Incidencia, IncidenciaVoley, Jugador } from './api'

export function esDeVoley(i: Incidencia): i is IncidenciaVoley {
  return 'set' in i
}

/** Para ordenar en el tiempo: el minuto en fútbol; en vóley, el set y los puntos ya jugados en él. */
export function orden(i: Incidencia): number {
  return esDeVoley(i) ? i.set * 1000 + i.puntos_a + i.puntos_b : i.minuto
}

/** Junto a un jugador: «14'» en fútbol, «S2» (set 2) en vóley. */
export function momentoCorto(i: Incidencia): string {
  return esDeVoley(i) ? `S${i.set}` : `${i.minuto}'`
}

/** En la lista de incidencias: «14'» en fútbol; en vóley, el set y el marcador de ese set en ese momento. */
export function momento(i: Incidencia): { principal: string; detalle?: string } {
  return esDeVoley(i) ? { principal: `Set ${i.set}`, detalle: `${i.puntos_a}-${i.puntos_b}` } : { principal: `${i.minuto}'` }
}

/** Una incidencia vista desde un jugador. En un cambio, `entra` dice si ese jugador es el que entra (si no, es el que sale). */
export interface Marca { incidencia: Incidencia; entra: boolean }

/** Las marcas de cada jugador (por id) en orden cronológico. Las incidencias anónimas no cuentan; un cambio cuenta para los dos. */
export function marcasPorJugador(incidencias: Incidencia[]): Map<number, Marca[]> {
  const porJugador = new Map<number, Marca[]>()
  const anotar = (id: number | undefined, marca: Marca) => {
    if (id !== undefined) porJugador.set(id, [...(porJugador.get(id) ?? []), marca])
  }
  for (const i of [...incidencias].sort((x, y) => orden(x) - orden(y))) {
    anotar(i.jugador, { incidencia: i, entra: false })
    anotar(i.entra, { incidencia: i, entra: true })
  }
  return porJugador
}

/** El jugador de una incidencia, buscado entre titulares y suplentes de su equipo. */
export function buscarJugador(alineacion: AlineacionEquipo, id: number | undefined): Jugador | undefined {
  if (id === undefined) return undefined
  return [...alineacion.titulares, ...alineacion.suplentes].find((j) => j.id === id)
}

export function hayAlineacion(alineacion: AlineacionEquipo): boolean {
  return alineacion.titulares.length + alineacion.suplentes.length > 0
}
