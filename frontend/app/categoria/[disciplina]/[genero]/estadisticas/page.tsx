import { notFound, redirect } from 'next/navigation'
import { api } from '@/lib/api'
import { tiposDe } from '@/lib/competicion/estadisticas'

// Abre la primera tabla del deporte (goles en fútbol, tarjetas amarillas en vóley).
export default async function Estadisticas({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const d = (await api.disciplinas()).find((x) => String(x.id) === disciplina)
  if (!d) notFound()
  redirect(`/categoria/${disciplina}/${genero}/estadisticas/${tiposDe(d.tipo)[0].slug}`)
}
