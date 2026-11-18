import { AutoRefresh } from '@/components/AutoRefresh'
import { TablaPosiciones } from '@/components/TablaPosiciones'
import { api, type FilaFutbol, type FilaVoley } from '@/lib/api'

// Solo la tabla del grupo en que juega este equipo (el grupo se deduce de sus partidos), con su fila resaltada.
export default async function TablaEquipo({ params }: { params: Promise<{ id: string; equipo: string }> }) {
  const { equipo: equipoId } = await params
  const equipo = await api.equipo(Number(equipoId))
  if (!equipo) return <p className="vacio">Equipo no encontrado.</p>

  const filtros = { disciplina: equipo.disciplina, genero: equipo.genero }
  const [partidos, fases] = await Promise.all([api.partidos(filtros), api.fases(filtros)])
  const delGrupo = new Set(
    partidos.filter((p) => p.equipo_a?.id === equipo.id || p.equipo_b?.id === equipo.id).map((p) => p.fase_grupo.id),
  )
  const grupos = fases.filter((f) => f.tipo === 'grupo' && delGrupo.has(f.id))
  const tablas = await Promise.all(
    grupos.map(async (fase) => ({ fase, filas: await api.posiciones<FilaFutbol | FilaVoley>(fase.id) })),
  )

  if (!grupos.length) return <p className="vacio">{equipo.pais.nombre} aún no tiene partidos de grupo, así que no hay tabla.</p>
  return (
    <>
      {tablas.map(({ fase, filas }) => (
        <section key={fase.id}>
          <h2>Tabla de posiciones · {fase.nombre}</h2>
          {filas?.length ? (
            <TablaPosiciones filas={filas} deporte={fase.deporte} destacar={equipo.id} />
          ) : (
            <p className="vacio">La tabla aún no está disponible.</p>
          )}
        </section>
      ))}
      <AutoRefresh />
    </>
  )
}
