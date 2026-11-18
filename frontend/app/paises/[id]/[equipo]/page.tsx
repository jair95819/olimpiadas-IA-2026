import { redirect } from 'next/navigation'

export default async function Equipo({ params }: { params: Promise<{ id: string; equipo: string }> }) {
  const { id, equipo } = await params
  redirect(`/paises/${id}/${equipo}/resultados`)
}
