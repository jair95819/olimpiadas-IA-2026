import { api, type Fase, type FilaFutbol, type FilaVoley, type Genero, type Partido } from '../api'
import { armarLlaves, soloFinal, type Llaves } from './llaves'
import { rutaGrupos } from '../comun/rutas'

export interface Eliminatoria {
  /** Llaves de semifinales y final (o solo la final, si es un partido único); null si el formato no las tiene. */
  llaves: Llaves | null
  /** Sin llaves (por ejemplo, el partido único del fútbol femenino): los partidos de cada fase de eliminatoria. */
  otras: { fase: Fase; partidos: Partido[] }[]
  /** A la Fase de Grupos del deporte, si la tiene (el fútbol femenino, un solo partido, no): para el botón «Ver grupos». */
  hrefGrupos: string | null
}

export async function cargarEliminatoria(disciplina: number | string, genero: Genero | string): Promise<Eliminatoria> {
  const [fases, partidos] = await Promise.all([api.fases({ disciplina, genero }), api.partidos({ disciplina, genero })])
  const grupos = fases.filter((f) => f.tipo === 'grupo')
  const tablas = await Promise.all(
    grupos.map(async (fase) => ({ fase, filas: (await api.posiciones<FilaFutbol | FilaVoley>(fase.id)) ?? [] })),
  )

  const hrefGrupos = grupos.length ? rutaGrupos(disciplina, genero) : null
  const conLlaves = fases.length ? armarLlaves(fases[0].deporte, tablas, partidos) : null
  if (conLlaves) return { llaves: conLlaves, otras: [], hrefGrupos }

  const otras = fases
    .filter((f) => f.tipo === 'eliminatoria')
    .map((fase) => ({ fase, partidos: partidos.filter((p) => p.fase_grupo.id === fase.id) }))
    .filter((x) => x.partidos.length)
  // Un solo partido en total (el fútbol femenino) se muestra como final; si hay más, se listan.
  if (otras.length === 1 && otras[0].partidos.length === 1) {
    return { llaves: soloFinal(otras[0].partidos[0], otras[0].fase.nombre), otras: [], hrefGrupos }
  }
  return { llaves: null, otras, hrefGrupos }
}
