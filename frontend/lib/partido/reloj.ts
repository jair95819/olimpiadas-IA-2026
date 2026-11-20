import type { Partido, RelojFutbol } from '../api'
import { esWalkover } from './marcador.ts'

// Reloj de un partido de fútbol: dos tiempos de 15 minutos (30 de juego) y tiempo adicional. Es la misma regla de
// `torneo/reloj.py` (Django) y de `panel/static/panel/panel.js` (la Mesa): los tres deben coincidir.
//
// No hay un contador corriendo en el servidor: el partido trae las marcas de hora y el minuto se calcula con la hora de ahora.
// El reloj se muestra con segundos: «07:32»; pasados los 15:00 de un tiempo sin que la Mesa lo finalice sigue en tiempo
// adicional, «15+00:30» («30+00:30» en el segundo; el segundo tiempo arranca en el 15:00). Las incidencias, en cambio, llevan
// el minuto que está en juego (a los 07:32 es el 8') y, en tiempo adicional, `adicional` (15+2').

export const MINUTOS_POR_TIEMPO = 15

export type Periodo = 'sin_iniciar' | 'primer_tiempo' | 'entretiempo' | 'segundo_tiempo' | 'terminado'

export interface EstadoReloj {
  periodo: Periodo
  /** «1T», «Entretiempo», «2T», «Final». */
  etiqueta: string
  /** El minuto en juego (hasta 15 en el primer tiempo y 30 en el segundo) y, aparte, los que van de tiempo adicional. */
  minuto: number
  adicional: number
  /** Lo que se escribe en pantalla: «07:32», «15+00:30» o «Entretiempo». Vacío si no empezó. */
  texto: string
  /** Minutos de tiempo adicional que anunció el árbitro para el tiempo en que está. */
  anunciado: number
}

const ETIQUETAS: Record<Periodo, string> = {
  sin_iniciar: 'Sin iniciar', primer_tiempo: '1T', entretiempo: 'Entretiempo', segundo_tiempo: '2T', terminado: 'Final',
}

/** El minuto de una incidencia: «23'» o, en tiempo adicional, «15+2'». */
export function textoMinuto(minuto: number, adicional = 0): string {
  return adicional ? `${minuto}+${adicional}'` : `${minuto}'`
}

const dos = (n: number) => String(n).padStart(2, '0')

/** El reloj con segundos: `base` son los minutos jugados antes de este tiempo (0 o 15) y `segundos` los corridos en él. */
export function textoReloj(base: number, segundos: number): string {
  if (segundos < MINUTOS_POR_TIEMPO * 60) {
    const total = base * 60 + segundos
    return `${dos(Math.floor(total / 60))}:${dos(total % 60)}`
  }
  const extra = segundos - MINUTOS_POR_TIEMPO * 60
  return `${base + MINUTOS_POR_TIEMPO}+${dos(Math.floor(extra / 60))}:${dos(extra % 60)}`
}

export function periodoDe(r: RelojFutbol | null | undefined): Periodo {
  if (!r || !r.inicio_1t) return 'sin_iniciar'
  if (r.fin) return 'terminado'
  if (r.inicio_2t) return 'segundo_tiempo'
  return r.fin_1t ? 'entretiempo' : 'primer_tiempo'
}

const hora = (t: string | null): number | null => (t ? Date.parse(t) : null)

/** El reloj en `ahora` (milisegundos). Detenido (entretiempo o terminado), marca la hora en que se detuvo. */
export function estadoReloj(r: RelojFutbol | null | undefined, ahora: number): EstadoReloj {
  const periodo = periodoDe(r)
  if (!r || periodo === 'sin_iniciar') return { periodo, etiqueta: ETIQUETAS[periodo], minuto: 0, adicional: 0, texto: '', anunciado: 0 }
  const segundo = !!r.inicio_2t
  const desde = hora(segundo ? r.inicio_2t : r.inicio_1t) as number
  const hasta = (segundo ? hora(r.fin) : (hora(r.fin_1t) ?? hora(r.fin))) ?? ahora
  const base = segundo ? MINUTOS_POR_TIEMPO : 0
  const segundos = Math.max(0, Math.floor((hasta - desde) / 1000))
  const jugado = base + Math.floor(segundos / 60) + 1
  const tope = base + MINUTOS_POR_TIEMPO
  const minuto = Math.min(jugado, tope)
  const adicional = Math.max(0, jugado - tope)
  return {
    periodo,
    etiqueta: ETIQUETAS[periodo],
    minuto,
    adicional,
    texto: periodo === 'entretiempo' ? 'Entretiempo' : textoReloj(base, segundos),
    anunciado: periodo === 'segundo_tiempo' || periodo === 'terminado' ? r.adicional_2t : r.adicional_1t,
  }
}

/** Las marcas del reloj de un partido de fútbol (en vivo o terminado); null si no hay (otro deporte, walkover o anterior al reloj). */
export function relojDe(p: Partido): RelojFutbol | null {
  if (p.fase_grupo.deporte !== 'futbol' || esWalkover(p.detalle)) return null
  return ('reloj' in p.detalle && p.detalle.reloj) || null
}

/** El reloj de un partido de fútbol que se está jugando; null si no corresponde (no está en vivo o no tiene reloj). */
export function relojEnVivo(p: Partido): RelojFutbol | null {
  return p.estado === 'en_vivo' ? relojDe(p) : null
}

export type ClaveHito = 'INICIO_1T' | 'FIN_1T' | 'INICIO_2T' | 'FIN'

/** Lo que va marcando el reloj entre las incidencias: el inicio y el fin de cada tiempo (igual que `reloj.hitos` de Django). */
export interface Hito {
  clave: ClaveHito
  etiqueta: string
  /** La hora del reloj en ese momento: «00:00», «15+00:40». */
  texto: string
  /** Dónde va entre las incidencias: lo que empieza (peso -1) antes de las de ese minuto y lo que termina (peso 1) después. */
  minuto: number
  adicional: number
  peso: -1 | 1
}

const ETIQUETAS_HITO: Record<ClaveHito, string> = {
  INICIO_1T: 'Inicio del partido',
  FIN_1T: 'Fin del primer tiempo',
  INICIO_2T: 'Inicio del segundo tiempo',
  FIN: 'Fin del partido',
}

/** Los hitos que ya ocurrieron, en orden. */
export function hitosDelReloj(r: RelojFutbol | null | undefined): Hito[] {
  if (!r || periodoDe(r) === 'sin_iniciar') return []
  const segundosEntre = (desde: string | null, hasta: string | null) => Math.floor(((hora(hasta) as number) - (hora(desde) as number)) / 1000)
  const hito = (clave: ClaveHito, base: number, segundos: number, peso: -1 | 1): Hito => {
    const jugado = base + Math.floor(segundos / 60) + 1
    const tope = base + MINUTOS_POR_TIEMPO
    return {
      clave, etiqueta: ETIQUETAS_HITO[clave], texto: textoReloj(base, segundos), peso,
      minuto: Math.min(jugado, tope), adicional: Math.max(0, jugado - tope),
    }
  }
  const lista: Hito[] = [{ ...hito('INICIO_1T', 0, 0, -1), minuto: 0 }]
  if (r.fin_1t) lista.push(hito('FIN_1T', 0, segundosEntre(r.inicio_1t, r.fin_1t), 1))
  if (r.inicio_2t) lista.push(hito('INICIO_2T', MINUTOS_POR_TIEMPO, 0, -1))
  if (r.fin) {
    lista.push(
      r.inicio_2t
        ? hito('FIN', MINUTOS_POR_TIEMPO, segundosEntre(r.inicio_2t, r.fin), 1)
        : hito('FIN', 0, segundosEntre(r.inicio_1t, r.fin_1t ?? r.fin), 1), // terminó en el primer tiempo o en el entretiempo
    )
  }
  return lista
}
