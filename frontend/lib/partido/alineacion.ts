import type { AlineacionEquipo, Incidencia, IncidenciaVoley, Jugador, RelojFutbol } from '../api'
import { hitosDelReloj, textoMinuto, type Hito } from './reloj.ts'

export function esDeVoley(i: Incidencia): i is IncidenciaVoley {
  return 'set' in i
}

/** Para ordenar en el tiempo: el minuto en fútbol (el tiempo adicional va después del minuto 15 o 30); en vóley, el set y los puntos ya jugados en él. */
export function orden(i: Incidencia): number {
  return esDeVoley(i) ? i.set * 1000 + i.puntos_a + i.puntos_b : i.minuto + (i.adicional ?? 0) / 100
}

/** Junto a un jugador: «14'» o «15+2'» en fútbol, «S2» (set 2) en vóley. */
export function momentoCorto(i: Incidencia): string {
  return esDeVoley(i) ? `S${i.set}` : textoMinuto(i.minuto, i.adicional)
}

/** En la lista de incidencias: «14'» o «15+2'» en fútbol; en vóley, el set y el marcador de ese set en ese momento. */
export function momento(i: Incidencia): { principal: string; detalle?: string } {
  return esDeVoley(i) ? { principal: `Set ${i.set}`, detalle: `${i.puntos_a}-${i.puntos_b}` } : { principal: textoMinuto(i.minuto, i.adicional) }
}

/** Una incidencia vista desde un jugador. En un cambio, `entra` dice si ese jugador es el que entra (si no, es el que sale). */
export interface Marca { incidencia: Incidencia; entra: boolean }

/** Una fila de la lista de incidencias: una incidencia o un hito del reloj (inicio o fin de un tiempo). */
export type FilaDeTiempo = { hito: Hito } | { incidencia: Incidencia }

/** Las incidencias con el inicio y el fin de cada tiempo entre ellas, en orden. Sin reloj (o en vóley) quedan como vienen. */
export function lineaDeTiempo(incidencias: Incidencia[], reloj?: RelojFutbol | null): FilaDeTiempo[] {
  const filas: FilaDeTiempo[] = incidencias.map((incidencia) => ({ incidencia }))
  const hitos = hitosDelReloj(reloj)
  if (!hitos.length) return filas
  // (minuto, adicional, peso) en un solo número; la incidencia pesa 0, así que queda entre lo que empieza y lo que termina.
  const clave = (f: FilaDeTiempo) =>
    'hito' in f
      ? (f.hito.minuto * 100 + f.hito.adicional) * 3 + f.hito.peso + 1
      : ((f.incidencia as { minuto?: number }).minuto ?? 0) * 300 + ((f.incidencia as { adicional?: number }).adicional ?? 0) * 3 + 1
  return [...filas, ...hitos.map((hito) => ({ hito }))].sort((a, b) => clave(a) - clave(b)) // estable: las del mismo momento conservan su orden
}

/** Las marcas de cada jugador (por id) en orden cronológico. Las incidencias anónimas no cuentan; un cambio cuenta para los dos.
 * Las anuladas (y las anulaciones, que solo las documentan) no cuentan. */
export function marcasPorJugador(incidencias: Incidencia[]): Map<number, Marca[]> {
  const porJugador = new Map<number, Marca[]>()
  const anotar = (id: number | undefined, marca: Marca) => {
    if (id !== undefined) porJugador.set(id, [...(porJugador.get(id) ?? []), marca])
  }
  for (const i of [...incidencias].sort((x, y) => orden(x) - orden(y))) {
    if (('anulada' in i && i.anulada) || i.tipo === 'ANULACION') continue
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
