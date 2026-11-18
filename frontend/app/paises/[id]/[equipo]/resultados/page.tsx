import { AutoRefresh } from '@/components/AutoRefresh'
import { PartidoCard } from '@/components/PartidoCard'
import { api } from '@/lib/api'
import { ordenFase } from '@/lib/llaves'

// Solo los partidos de este equipo, por fase (grupo, semifinal, final).
export default async function ResultadosEquipo({ params }: { params: Promise<{ id: string; equipo: string }> }) {
  const { equipo: equipoId } = await params
  const equipo = await api.equipo(Number(equipoId))
  if (!equipo) return <p className="vacio">Equipo no encontrado.</p>

  const filtros = { disciplina: equipo.disciplina, genero: equipo.genero }
  const [partidos, fases] = await Promise.all([api.partidos(filtros), api.fases(filtros)])
  const suyos = partidos.filter((p) => p.equipo_a?.id === equipo.id || p.equipo_b?.id === equipo.id)
  const secciones = [...fases]
    .sort((a, b) => ordenFase(a) - ordenFase(b))
    .map((fase) => ({ fase, partidos: suyos.filter((p) => p.fase_grupo.id === fase.id) }))
    .filter((s) => s.partidos.length)

  if (!secciones.length) return <p className="vacio">{equipo.pais.nombre} aún no tiene partidos.</p>
  return (
    <>
      <div className="grupos">
        {secciones.map(({ fase, partidos }) => (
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
