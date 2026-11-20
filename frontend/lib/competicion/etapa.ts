// En qué fase está una competición ahora mismo: fase de grupos, semifinales, final, partido único… o terminada.
// Función pura (no pide nada a la API) para probarla con `npm test`.
//
// Las fases se agrupan en etapas, en el orden del torneo: grupos, semifinal, final, lo demás (cada fase suelta es su etapa,
// como «Partido único»). La etapa actual es la primera que no está terminada: tiene partidos sin jugar o todavía no tiene
// ninguno (por ejemplo, las semifinales cuando los grupos acaban de terminar y aún no se programan).

import type { Equipo, Fase, Partido } from '../api'
import { esFinal, esSemifinal, ordenFase } from './llaves.ts' // con extensión: así también corre con `node --test`

export interface Etapa {
  /** «Fase de grupos», «Semifinales», «Final», el nombre de la fase suelta («Partido único»), o «Finalizado». */
  nombre: string
  terminada: boolean
  jugados: number
  total: number
  enVivo: boolean
  /** Solo cuando la competición terminó: quien ganó el último partido. */
  campeon: Equipo | null
}

interface Grupo { orden: number; nombre: string; ids: Set<number> }

function etapas(fases: Fase[]): Grupo[] {
  const grupos = fases.filter((f) => f.tipo === 'grupo')
  const porClave = new Map<string, Grupo>()
  for (const f of [...fases].sort((a, b) => ordenFase(a) - ordenFase(b) || a.nombre.localeCompare(b.nombre))) {
    const orden = ordenFase(f)
    const clave = orden === 3 ? `otra-${f.id}` : String(orden)
    let g = porClave.get(clave)
    if (!g) {
      const nombre =
        f.tipo === 'grupo' ? (grupos.length === 1 ? f.nombre : 'Fase de grupos')
        : esSemifinal(f) ? 'Semifinales'
        : esFinal(f) ? 'Final'
        : f.nombre
      g = { orden, nombre, ids: new Set() }
      porClave.set(clave, g)
    }
    g.ids.add(f.id)
  }
  return [...porClave.values()]
}

export function etapaActual(fases: Fase[], partidos: Partido[]): Etapa {
  const lista = etapas(fases)
  for (const etapa of lista) {
    const suyos = partidos.filter((p) => etapa.ids.has(p.fase_grupo.id))
    const jugados = suyos.filter((p) => p.estado === 'finalizado').length
    if (suyos.length === 0 || jugados < suyos.length) {
      return { nombre: etapa.nombre, terminada: false, jugados, total: suyos.length, enVivo: suyos.some((p) => p.estado === 'en_vivo'), campeon: null }
    }
  }
  const ultima = lista.at(-1)
  const cierre = partidos.filter((p) => ultima?.ids.has(p.fase_grupo.id)).sort((a, b) => a.fecha_hora.localeCompare(b.fecha_hora)).at(-1)
  const campeon = cierre?.ganador ? (cierre.equipo_a?.id === cierre.ganador ? cierre.equipo_a : cierre.equipo_b) : null
  return { nombre: 'Finalizado', terminada: true, jugados: partidos.length, total: partidos.length, enVivo: false, campeon }
}
