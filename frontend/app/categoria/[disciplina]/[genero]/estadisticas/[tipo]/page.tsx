import { notFound } from 'next/navigation'
import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { TablaEstadistica } from '@/components/tablas/TablaEstadistica'
import { api } from '@/lib/api'
import { tipoPorSlug } from '@/lib/competicion/estadisticas'

export default async function Tabla({ params }: { params: Promise<{ disciplina: string; genero: string; tipo: string }> }) {
  const { disciplina, genero, tipo: slug } = await params
  const d = (await api.disciplinas()).find((x) => String(x.id) === disciplina)
  const tipo = d && tipoPorSlug(slug, d.tipo)
  if (!tipo) notFound()

  const estadisticas = await api.estadisticas({ disciplina, genero })
  return (
    <>
      <TablaEstadistica filas={estadisticas?.[tipo.slug] ?? []} tipo={tipo} />
      <AutoRefresh />
    </>
  )
}
