import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { TablaPosiciones } from '@/components/tablas/TablaPosiciones'
import { api, type FilaFutbol, type FilaVoley } from '@/lib/api'
import { clasifican } from '@/lib/competicion/clasifican'

// Una tabla por grupo; el subtítulo es solo el nombre del grupo («Grupo A»).
export default async function FaseDeGrupos({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const fases = await api.fases({ disciplina, genero })
  const grupos = fases.filter((f) => f.tipo === 'grupo')
  const tablas = await Promise.all(
    grupos.map(async (fase) => ({ fase, filas: await api.posiciones<FilaFutbol | FilaVoley>(fase.id) })),
  )

  if (!grupos.length) return <p className="vacio">Esta categoría no tiene fase de grupos, así que no hay tabla.</p>
  return (
    <>
      {tablas.map(({ fase, filas }) => (
        <section key={fase.id}>
          <h2>{fase.nombre}</h2>
          {filas?.length ? (
            <TablaPosiciones filas={filas} deporte={fase.deporte} clasifican={clasifican(fase.deporte, fases)} />
          ) : (
            <p className="vacio">La tabla aún no está disponible.</p>
          )}
        </section>
      ))}
      <AutoRefresh />
    </>
  )
}
