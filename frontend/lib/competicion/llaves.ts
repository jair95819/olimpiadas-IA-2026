// Llaves de la eliminatoria: quién juega contra quién según las tablas de grupo.
// Es una función pura (sin pedir nada a la API) para poder probarla con `npm test`.
//
// Regla de las Olimpiadas:
//   Fútbol (dos grupos)  semifinal 1 = 1.º del A vs 2.º del B; semifinal 2 = 1.º del B vs 2.º del A.
//   Vóley (todos contra todos)  semifinal 1 = 1.º vs 4.º; semifinal 2 = 2.º vs 3.º.
//   La final enfrenta a los ganadores de las dos semifinales.
//   Fútbol: el tercer puesto enfrenta a los perdedores de las dos semifinales (no hay en vóley).
//
// Los partidos que ya existen en el sistema mandan: la regla solo dice qué cruces esperar y rellena con
// «1.º Grupo A»… lo que todavía no se sabe. Las fases de eliminatoria se reconocen por su nombre:
// «Semifinal» y «Final» (cualquier nombre que contenga «semi», o «final» sin «semi»).

import type { Deporte, Equipo, Fase, Fila, FilaFutbol, FilaVoley, Partido } from '../api'

export interface Tabla { fase: Fase; filas: Fila<FilaFutbol | FilaVoley>[] }
/**
 * Un lugar del cruce: el equipo si ya se sabe, y la etiqueta de dónde sale («1.º Grupo A»).
 * `provisional` es quien ocupa ese puesto en la tabla de hoy, aunque el grupo no haya terminado: no se muestra,
 * solo orienta a qué cruce pertenece un partido que ya tiene un equipo confirmado.
 */
export interface Casilla { equipo: Equipo | null; etiqueta: string; provisional?: Equipo | null }
export interface Cruce { id: string; titulo: string; a: Casilla; b: Casilla; partido: Partido | null }
export interface Llaves {
  /** Las dos semifinales; vacío cuando la competición se define en un partido único (solo hay «final»). */
  semifinales: Cruce[]
  final: Cruce
  /** Ganador de la final, cuando ya terminó. */
  campeon: Equipo | null
  /** Partido por el tercer puesto (perdedores de las semifinales). Null si el deporte no lo tiene. */
  tercero: Cruce | null
  /** Partidos de semifinal registrados que no coinciden con la regla: se muestran igual, no se esconde nada. */
  sueltos: Partido[]
}

export const esSemifinal = (f: Fase) => f.tipo === 'eliminatoria' && /semi/i.test(f.nombre)
export const esFinal = (f: Fase) => f.tipo === 'eliminatoria' && /final/i.test(f.nombre) && !/semi/i.test(f.nombre)
export const esTercero = (f: Fase) => f.tipo === 'eliminatoria' && /tercer/i.test(f.nombre)

/** Orden de las fases de una categoría: grupos, semifinal, tercer puesto, final, lo demás. */
export function ordenFase(f: Fase) {
  if (f.tipo === 'grupo') return 0
  if (esSemifinal(f)) return 1
  if (esTercero(f)) return 2
  return esFinal(f) ? 3 : 4
}

const antes = (a: Partido, b: Partido) => a.fecha_hora.localeCompare(b.fecha_hora) || a.id - b.id
const entre = (p: Partido, x: number, y: number) =>
  (p.equipo_a?.id === x && p.equipo_b?.id === y) || (p.equipo_a?.id === y && p.equipo_b?.id === x)
const deEquipo = (equipo: Equipo | null): Casilla => ({ equipo, etiqueta: equipo ? '' : 'Por definir' })

/** Un equipo cabe en una casilla si ya es el de esa casilla o si la casilla todavía no sabe quién es. */
const cabe = (equipo: Equipo | null, casilla: Casilla) => !equipo || !casilla.equipo || casilla.equipo.id === equipo.id

const coincide = (equipo: Equipo | null, casilla: Casilla) => (equipo && casilla.provisional?.id === equipo.id ? 1 : 0)

/**
 * Cómo encaja un partido en un cruce: A con A (`directo`) o A con B (`cruzado`), o null si no encaja. `puntos` cuenta los
 * equipos del partido que ya van en ese lugar según la tabla de hoy; de dos cruces posibles gana el de más puntos.
 */
function encaje(p: Partido, a: Casilla, b: Casilla): { modo: 'directo' | 'cruzado'; puntos: number } | null {
  const directo = cabe(p.equipo_a, a) && cabe(p.equipo_b, b) ? coincide(p.equipo_a, a) + coincide(p.equipo_b, b) : -1
  const cruzado = cabe(p.equipo_a, b) && cabe(p.equipo_b, a) ? coincide(p.equipo_a, b) + coincide(p.equipo_b, a) : -1
  if (directo < 0 && cruzado < 0) return null
  return cruzado > directo ? { modo: 'cruzado', puntos: cruzado } : { modo: 'directo', puntos: directo }
}

/** El partido real manda: los equipos que ya tiene quedan en el cruce, conservando de dónde sale cada lugar («1.º Grupo B»). */
function fijarEquipos(cruce: Cruce, p: Partido, modo: 'directo' | 'cruzado') {
  const [ea, eb] = modo === 'directo' ? [p.equipo_a, p.equipo_b] : [p.equipo_b, p.equipo_a]
  if (ea) cruce.a = { ...cruce.a, equipo: ea }
  if (eb) cruce.b = { ...cruce.b, equipo: eb }
  cruce.partido = p
}

/** Un grupo está completo cuando todos contra todos ya se jugó. Hasta entonces los puestos son provisionales. */
function grupoCompleto({ fase, filas }: Tabla, partidos: Partido[]) {
  const n = filas.length
  const suyos = partidos.filter((p) => p.fase_grupo.id === fase.id)
  return n > 1 && suyos.length >= (n * (n - 1)) / 2 && suyos.every((p) => p.estado === 'finalizado')
}

function clasificado(tabla: Tabla, completo: boolean, puesto: number, etiqueta: string): Casilla {
  const fila = tabla.filas.find((f) => f.posicion === puesto)
  // Un empate sin resolver deja el puesto abierto hasta que la organización lo defina.
  const provisional = fila?.equipo ?? null
  return completo && fila && !fila.empate_pendiente ? { equipo: fila.equipo, etiqueta, provisional } : { equipo: null, etiqueta, provisional }
}

function emparejamientos(deporte: Deporte, tablas: Tabla[], partidos: Partido[]): [Casilla, Casilla][] | null {
  const grupos = [...tablas].sort((x, y) => x.fase.nombre.localeCompare(y.fase.nombre))
  if (deporte === 'futbol' && grupos.length === 2) {
    const [a, b] = grupos
    const [ca, cb] = [grupoCompleto(a, partidos), grupoCompleto(b, partidos)]
    const en = (t: Tabla, completo: boolean, puesto: number) => clasificado(t, completo, puesto, `${puesto}.º ${t.fase.nombre}`)
    return [[en(a, ca, 1), en(b, cb, 2)], [en(b, cb, 1), en(a, ca, 2)]]
  }
  if (deporte === 'voley' && grupos.length === 1) {
    const [t] = grupos
    const completo = grupoCompleto(t, partidos)
    const en = (puesto: number) => clasificado(t, completo, puesto, `${puesto}.º lugar`)
    return [[en(1), en(4)], [en(2), en(3)]]
  }
  return null
}

function ganadorDe(cruce: Cruce): Equipo | null {
  const p = cruce.partido
  if (!p || p.estado !== 'finalizado' || !p.ganador) return null
  return p.equipo_a?.id === p.ganador ? p.equipo_a : p.equipo_b
}

function perdedorDe(cruce: Cruce): Equipo | null {
  const p = cruce.partido
  if (!p || p.estado !== 'finalizado' || !p.ganador) return null
  return p.equipo_a?.id === p.ganador ? p.equipo_b : p.equipo_a
}

/** Las llaves de una categoría, o null si su formato no tiene (por ejemplo, un partido único). */
export function armarLlaves(deporte: Deporte, tablas: Tabla[], partidos: Partido[]): Llaves | null {
  const pares = emparejamientos(deporte, tablas, partidos)
  if (!pares) return null

  const reales = partidos.filter((p) => esSemifinal(p.fase_grupo)).sort(antes)
  const usados = new Set<number>()
  const semifinales: Cruce[] = pares.map(([a, b], i) => {
    const partido = a.equipo && b.equipo
      ? reales.find((p) => !usados.has(p.id) && entre(p, a.equipo!.id, b.equipo!.id)) ?? null
      : null
    if (partido) usados.add(partido.id)
    return { id: `semifinal-${i + 1}`, titulo: `Semifinal ${i + 1}`, a, b, partido }
  })

  // Una semifinal ya programada pero sin los dos equipos (o con los dos, pero antes de que terminen los grupos) no se engancha
  // por sus equipos: va al primer cruce libre al que le quepa, en orden de hora, y deja en él los equipos que ya tiene. Así
  // su hora y su sede se ven en el cruce, y el equipo confirmado también, antes de saber quién es el rival.
  for (const p of reales.filter((x) => !usados.has(x.id))) {
    let mejor: { cruce: Cruce; modo: 'directo' | 'cruzado'; puntos: number } | null = null
    for (const cruce of semifinales) {
      const e = cruce.partido ? null : encaje(p, cruce.a, cruce.b)
      if (e && (!mejor || e.puntos > mejor.puntos)) mejor = { cruce, ...e }
    }
    if (!mejor) continue
    fijarEquipos(mejor.cruce, p, mejor.modo)
    usados.add(p.id)
  }

  const real = partidos.filter((p) => esFinal(p.fase_grupo)).sort(antes)[0] ?? null
  const esperando = [
    { equipo: ganadorDe(semifinales[0]), etiqueta: 'Ganador semifinal 1' },
    { equipo: ganadorDe(semifinales[1]), etiqueta: 'Ganador semifinal 2' },
  ]
  // La final real manda; si todavía no sabe uno de sus equipos, ese lugar sigue esperando al ganador de su semifinal.
  const final: Cruce = {
    id: 'final',
    titulo: 'Final',
    a: real?.equipo_a ? deEquipo(real.equipo_a) : esperando[0],
    b: real?.equipo_b ? deEquipo(real.equipo_b) : esperando[1],
    partido: real,
  }

  // El tercer puesto solo existe en fútbol (dos semifinales). Si hay un partido de tercer puesto que no encaja, va a sueltos.
  const terceros = partidos.filter((p) => esTercero(p.fase_grupo)).sort(antes)
  const tercero: Cruce | null = deporte === 'futbol' && semifinales.length === 2
    ? (() => {
        const real = terceros[0] ?? null
        const esperandoTercero = [
          { equipo: perdedorDe(semifinales[0]), etiqueta: 'Perdedor semifinal 1' },
          { equipo: perdedorDe(semifinales[1]), etiqueta: 'Perdedor semifinal 2' },
        ]
        return {
          id: 'tercero',
          titulo: 'Tercer puesto',
          a: real?.equipo_a ? deEquipo(real.equipo_a) : esperandoTercero[0],
          b: real?.equipo_b ? deEquipo(real.equipo_b) : esperandoTercero[1],
          partido: real,
        }
      })()
    : null
  const sobrantes = tercero ? terceros.slice(1) : terceros

  return {
    semifinales,
    final,
    campeon: ganadorDe(final),
    tercero,
    sueltos: [...reales.filter((p) => !usados.has(p.id)), ...sobrantes].sort(antes),
  }
}

/** Competición de un solo partido (el fútbol femenino): ese partido es la final, sin semifinales. */
export function soloFinal(partido: Partido, titulo: string): Llaves {
  const final: Cruce = { id: 'final', titulo, a: deEquipo(partido.equipo_a), b: deEquipo(partido.equipo_b), partido }
  return { semifinales: [], final, campeon: ganadorDe(final), tercero: null, sueltos: [] }
}

/**
 * La fase que se abre primero en las llaves del celular (que muestran una fase a la vez): la semifinal si alguna sigue por jugar (o sin
 * partido todavía) y, si no, la final (con el tercer puesto debajo).
 */
export function faseActiva(llaves: Llaves): 'semifinal' | 'final' {
  const pendiente = (c: Cruce) => c.partido?.estado !== 'finalizado'
  return llaves.semifinales.some(pendiente) ? 'semifinal' : 'final'
}
