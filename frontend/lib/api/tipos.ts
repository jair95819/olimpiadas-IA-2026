// Tipos de la API pública del Livescore (Django: /api/livescore/) y funciones para pedirla.
// Solo se usa desde el servidor, así que la URL del backend no llega al navegador.

export type Genero = 'masculino' | 'femenino' | 'mixto'
export type Deporte = 'futbol' | 'voley'
export type Estado = 'programado' | 'en_vivo' | 'finalizado'

export interface Pais { id: number; nombre: string; /** Archivo propio, como «banderas/peru.webp» (sale de /banderas); vacío si no tiene. */ bandera: string; /** Tres letras, a mano; vacía si no se la pusieron. */ abreviatura: string }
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
/** Un jugador del plantel con lo que lleva: partidos jugados, goles y asistencias (estos dos solo existen en fútbol). */
export interface JugadorDePlantel extends Jugador { partidos: number; goles: number; asistencias: number }
export interface EquipoDetalle extends Equipo { jugadores: JugadorDePlantel[] }

export type Lado = 'A' | 'B'
export type TipoIncidencia =
  | 'GOL' | 'AUTOGOL' | 'PENAL' | 'PENAL_SANCIONADO' | 'AMARILLA' | 'ROJA' | 'CAMBIO' | 'ANULACION' // fútbol
  | 'EXPULSION' | 'DESCALIFICACION' | 'TIEMPO' // vóley (además de AMARILLA, ROJA y CAMBIO)
interface IncidenciaComun {
  equipo: Lado
  tipo: TipoIncidencia
  /** Id de un jugador de la alineación de ese equipo (en un cambio, el que sale); sin él, la incidencia es anónima. */
  jugador?: number
  /** Solo en un CAMBIO: id del jugador que entra. */
  entra?: number
  /** Solo en un GOL de fútbol: id de quien dio el pase (de la alineación de ese equipo). */
  asistencia?: number
}
/** En fútbol: `minuto` (0 a 30, dos tiempos de 15) y, si cayó en tiempo adicional, `adicional` (15+2': minuto 15, adicional 2). */
export interface IncidenciaFutbol extends IncidenciaComun {
  minuto: number
  adicional?: number
  /** La incidencia se anuló (no cuenta en el marcador ni en las estadísticas); sigue en la lista, tachada. */
  anulada?: true
  /** Solo en una ANULACION: el tipo de incidencia que anula; `razon` es opcional. */
  anula?: Exclude<TipoIncidencia, 'ANULACION'>
  razon?: RazonAnulacion
}
export type RazonAnulacion = 'FALTA_PREVIA' | 'MANO' | 'FUERA_DE_JUEGO' | 'VAR'
/** En vóley el «cuándo» es el set y el marcador de ese set en ese momento. */
export interface IncidenciaVoley extends IncidenciaComun { set: number; puntos_a: number; puntos_b: number }
export type Incidencia = IncidenciaFutbol | IncidenciaVoley
/** Las marcas del reloj de un partido de fútbol (hora ISO con zona, o null si aún no ocurre); ver `lib/partido/reloj.ts`.
 * `adicional_*` son los minutos que anunció el árbitro. */
export interface RelojFutbol {
  inicio_1t: string | null
  fin_1t: string | null
  inicio_2t: string | null
  fin: string | null
  adicional_1t: number
  adicional_2t: number
}
/** `reloj` falta en los partidos que aún no empiezan y en los anteriores al reloj. */
export interface DetalleFutbol { goles_a: number; goles_b: number; incidencias: IncidenciaFutbol[]; reloj?: RelojFutbol }
export interface DetalleVoley {
  set_actual: number
  sets_a: number
  sets_b: number
  parciales: { set: number; puntos_a: number; puntos_b: number }[]
  incidencias: IncidenciaVoley[]
}
// `walkover` es el lado que gana.
export interface DetalleWalkover { walkover: Lado; notas_arbitro?: string }
export type Detalle = DetalleFutbol | DetalleVoley | DetalleWalkover

export interface Partido {
  id: number
  fase_grupo: Fase
  /** null mientras el equipo está por definir (una semifinal o final ya programada, por ejemplo). */
  equipo_a: Equipo | null
  equipo_b: Equipo | null
  ganador: number | null
  fecha_hora: string
  /** Dónde se juega; vacío mientras no se decide. */
  sede: string
  estado: Estado
  detalle: Detalle
}

/** Una fila de las estadísticas: el jugador con su equipo y cuántos goles, asistencias o tarjetas lleva. Empatados comparten posición. */
export interface FilaEstadistica { posicion: number; jugador: Jugador; equipo: Equipo; total: number }
export interface Estadisticas { goles: FilaEstadistica[]; asistencias: FilaEstadistica[]; amarillas: FilaEstadistica[]; rojas: FilaEstadistica[] }

export interface AlineacionEquipo { titulares: Jugador[]; suplentes: Jugador[] }
/** Solo la trae el partido individual, no la lista. */
export interface PartidoDetalle extends Partido { alineacion: Record<Lado, AlineacionEquipo> }

export interface FilaFutbol {
  pj: number; g: number; e: number; p: number; gf: number; gc: number; dg: number; pts: number
}
export interface FilaVoley {
  pj: number; g: number; p: number; sf: number; sc: number; ds: number; pf: number; pc: number; dp: number; pts: number
}
export type Fila<T> = T & { posicion: number; equipo: Equipo; empate_pendiente: boolean }
