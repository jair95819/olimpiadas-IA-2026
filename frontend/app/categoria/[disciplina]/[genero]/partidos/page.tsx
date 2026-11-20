import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { PartidoCard } from '@/components/partido/PartidoCard'
import { api } from '@/lib/api'
import { ordenFase } from '@/lib/competicion/llaves'

export default async function Partidos({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const [partidos, fases] = await Promise.all([
    api.partidos({ disciplina, genero }),
    api.fases({ disciplina, genero }),
  ])
  // Grupos primero, luego semifinal y final; dentro de cada etapa se conserva el orden de la API.
  const orden = [...fases].sort((a, b) => ordenFase(a) - ordenFase(b))
  const secciones = orden
    .map((fase) => ({ fase, partidos: partidos.filter((p) => p.fase_grupo.id === fase.id) }))
    .filter((s) => s.partidos.length)

  if (!secciones.length) return <p className="vacio">Aún no hay partidos en esta categoría.</p>
  // Grupos: sus partidos lado a lado. Semifinal, tercer puesto y final: apiladas abajo, en ese orden.
  const grupos = secciones.filter((s) => s.fase.tipo === 'grupo')
  const eliminatoria = secciones.filter((s) => s.fase.tipo !== 'grupo')
  return (
    <>
      <div className="fases-grupo">
        {grupos.map(({ fase, partidos }) => (
          <section key={fase.id} className="grupo">
            <h2>{fase.nombre}</h2>
            <div className="partidos lado-a-lado">{partidos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
          </section>
        ))}
      </div>
      <div className="fases-eliminatoria">
        {eliminatoria.map(({ fase, partidos }) => (
          <section key={fase.id} className="grupo">
            <h2>{fase.nombre}</h2>
            <div className="partidos">{partidos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
          </section>
        ))}
      </div>
      <AutoRefresh />
    </>
  )
}
