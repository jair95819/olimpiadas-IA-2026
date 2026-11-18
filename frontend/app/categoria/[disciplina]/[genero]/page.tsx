import { redirect } from 'next/navigation'

export default async function Categoria({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  redirect(`/categoria/${disciplina}/${genero}/partidos`)
}
