import { AutoRefresh } from '@/components/AutoRefresh'
import { TablaPosiciones } from '@/components/TablaPosiciones'
import { api, type FilaFutbol, type FilaVoley } from '@/lib/api'

export default async function Posiciones({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const grupos = (await api.fases({ disciplina, genero })).filter((f) => f.tipo === 'grupo')
  const tablas = await Promise.all(
    grupos.map(async (fase) => ({ fase, filas: await api.posiciones<FilaFutbol | FilaVoley>(fase.id) })),
  )

  if (!grupos.length) return <p className="vacio">Esta categoría no tiene fase de grupos, así que no hay tabla.</p>
  return (
    <>
      {tablas.map(({ fase, filas }) => (
        <section key={fase.id}>
          <h2>Tabla de posiciones · {fase.nombre}</h2>
          {filas?.length ? (
            <TablaPosiciones filas={filas} deporte={fase.deporte} />
          ) : (
            <p className="vacio">La tabla aún no está disponible.</p>
          )}
        </section>
      ))}
      <AutoRefresh />
    </>
  )
}
