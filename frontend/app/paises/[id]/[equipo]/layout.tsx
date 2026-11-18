import { notFound } from 'next/navigation'
import type { ReactNode } from 'react'
import { Forma } from '@/components/Forma'
import { Pestanas } from '@/components/Pestanas'
import { api } from '@/lib/api'
import { GENERO } from '@/lib/formato'
import { rachaDe } from '@/lib/forma'

// Un equipo de un país (por ejemplo, Perú en fútbol masculino): sus resultados y la tabla de su grupo.
// La eliminatoria sí es de toda la competición, así que esa pestaña lleva a la completa.
export default async function EquipoLayout({
  children,
  params,
}: {
  children: ReactNode
  params: Promise<{ id: string; equipo: string }>
}) {
  const { id, equipo: equipoId } = await params
  const equipo = Number(equipoId) ? await api.equipo(Number(equipoId)) : null
  if (!equipo || String(equipo.pais.id) !== id) notFound()

  const filtros = { disciplina: equipo.disciplina, genero: equipo.genero }
  const [disciplinas, fases, partidos] = await Promise.all([api.disciplinas(), api.fases(filtros), api.partidos(filtros)])
  const disciplina = disciplinas.find((d) => d.id === equipo.disciplina)
  const base = `/paises/${id}/${equipo.id}`
  const conGrupos = fases.some((f) => f.tipo === 'grupo')

  const items = [
    { href: `/paises/${id}`, texto: `← ${equipo.pais.nombre}` },
    { href: `${base}/resultados`, texto: 'Resultados' },
    ...(conGrupos ? [{ href: `${base}/tablas`, texto: 'Tablas' }] : []),
    { href: `/eliminatoria/${equipo.disciplina}/${equipo.genero}`, texto: 'Eliminatoria' },
  ]
  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        {equipo.pais.bandera_url && <img className="bandera" src={equipo.pais.bandera_url} alt="" />}
        <h1>{equipo.pais.nombre}</h1>
        <p className="ciclo">{disciplina?.nombre} {GENERO[equipo.genero].toLowerCase()} · {equipo.ciclo.nombre}</p>
        <p className="forma-linea">Últimos partidos <Forma racha={rachaDe(equipo.id, partidos)} /></p>
        <Pestanas items={items} />
      </header>
      <div className="lamina-cuerpo">{children}</div>
      <footer className="lamina-pie">{equipo.pais.nombre} · Olimpiadas 2026</footer>
    </div>
  )
}
