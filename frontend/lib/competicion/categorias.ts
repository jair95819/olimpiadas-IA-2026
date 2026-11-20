import { api, type Deporte, type Genero } from '../api'
import { etapaActual, type Etapa } from './etapa'
import { GENERO } from '../comun/formato'
import { ordenFase } from './llaves'

// Categoría = deporte + género que tiene alguna fase («Fútbol masculino», «Vóley mixto»…).
export interface Categoria {
  clave: string // «<disciplina>/<género>», como en las rutas
  disciplina: number
  genero: Genero
  deporte: Deporte
  texto: string
  /** Nombres de sus fases en orden: grupos, semifinal, final. */
  fases: string[]
  /** En qué fase está la competición ahora. */
  etapa: Etapa
  href: string
}

export async function cargarCategorias(): Promise<Categoria[]> {
  const [fases, disciplinas, partidos] = await Promise.all([api.fases(), api.disciplinas(), api.partidos()])
  const porClave = new Map<string, Categoria>()
  for (const f of [...fases].sort((a, b) => ordenFase(a) - ordenFase(b) || a.nombre.localeCompare(b.nombre))) {
    const clave = `${f.disciplina}/${f.genero}`
    const existente = porClave.get(clave)
    if (existente) {
      existente.fases.push(f.nombre)
      continue
    }
    const disciplina = disciplinas.find((d) => d.id === f.disciplina)
    if (!disciplina) continue
    porClave.set(clave, {
      clave,
      disciplina: f.disciplina,
      genero: f.genero,
      deporte: disciplina.tipo,
      texto: `${disciplina.nombre} ${GENERO[f.genero].toLowerCase()}`,
      fases: [f.nombre],
      etapa: etapaActual(
        fases.filter((x) => x.disciplina === f.disciplina && x.genero === f.genero),
        partidos.filter((p) => p.fase_grupo.disciplina === f.disciplina && p.fase_grupo.genero === f.genero),
      ),
      href: `/categoria/${clave}/partidos`,
    })
  }
  return [...porClave.values()].sort((a, b) => a.texto.localeCompare(b.texto))
}
