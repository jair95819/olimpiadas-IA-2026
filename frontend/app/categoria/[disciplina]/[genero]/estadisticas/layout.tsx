import { notFound } from 'next/navigation'
import type { ReactNode } from 'react'
import { Pestanas } from '@/components/navegacion/Pestanas'
import { api } from '@/lib/api'
import { tiposDe } from '@/lib/competicion/estadisticas'

// Estadísticas de la categoría, con una pestaña por tabla: Goles, Asistencias, Tarjetas Amarillas y Tarjetas Rojas
// (en vóley solo las tarjetas: no hay goles ni asistencias). Siempre en una sola fila, que se desliza a los lados si no caben.
export default async function EstadisticasLayout({
  children,
  params,
}: {
  children: ReactNode
  params: Promise<{ disciplina: string; genero: string }>
}) {
  const { disciplina, genero } = await params
  const d = (await api.disciplinas()).find((x) => String(x.id) === disciplina)
  if (!d) notFound()

  const base = `/categoria/${disciplina}/${genero}/estadisticas`
  return (
    <>
      <Pestanas deslizable items={tiposDe(d.tipo).map((t) => ({ href: `${base}/${t.slug}`, texto: t.titulo }))} />
      {children}
    </>
  )
}
