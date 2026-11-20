import type { Fase, Partido } from '@/lib/api'
import { ordenFase } from '@/lib/competicion/llaves'
import { PartidoCard } from './PartidoCard'

// Los partidos de un equipo por fase (grupo, semifinal, final). `partidos` ya son solo los suyos.
export function ResultadosEquipo({ partidos, fases }: { partidos: Partido[]; fases: Fase[] }) {
  const secciones = [...fases]
    .sort((a, b) => ordenFase(a) - ordenFase(b))
    .map((fase) => ({ fase, partidos: partidos.filter((p) => p.fase_grupo.id === fase.id) }))
    .filter((s) => s.partidos.length)

  if (!secciones.length) return <p className="vacio">Aún no tiene partidos.</p>
  return (
    <>
      {secciones.map(({ fase, partidos }) => (
        <section key={fase.id}>
          <h3>{fase.nombre}</h3>
          <div className="partidos">{partidos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
        </section>
      ))}
    </>
  )
}
