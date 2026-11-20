import { notFound } from 'next/navigation'
import type { ReactNode } from 'react'
import { Pestanas } from '@/components/navegacion/Pestanas'
import { api, type Genero } from '@/lib/api'
import { GENERO } from '@/lib/comun/formato'

export default async function CategoriaLayout({
  children,
  params,
}: {
  children: ReactNode
  params: Promise<{ disciplina: string; genero: string }>
}) {
  const { disciplina, genero } = await params
  const [disciplinas, fases] = await Promise.all([api.disciplinas(), api.fases({ disciplina, genero })])
  const d = disciplinas.find((x) => String(x.id) === disciplina)
  if (!d || !(genero in GENERO)) notFound()

  const base = `/categoria/${disciplina}/${genero}`
  const nombre = `${d.nombre} ${GENERO[genero as Genero].toLowerCase()}`
  // Sin fase de grupos (el fútbol femenino, un solo partido) no hay tabla que enseñar. Orden: Partidos, Fase de Grupos, Eliminatoria, Estadísticas.
  const conGrupos = fases.some((f) => f.tipo === 'grupo')
  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        <h1>{nombre}</h1>
        <Pestanas deslizable items={[
          { href: `${base}/partidos`, texto: 'Partidos' },
          ...(conGrupos ? [{ href: `${base}/grupos`, texto: 'Fase de Grupos' }] : []),
          { href: `${base}/eliminatoria`, texto: 'Eliminatoria' },
          { href: `${base}/estadisticas`, texto: 'Estadísticas', prefijo: true },
        ]} />
      </header>
      <div className="lamina-cuerpo">{children}</div>
      <footer className="lamina-pie">{nombre} · Olimpiadas 2026</footer>
    </div>
  )
}
