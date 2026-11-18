import { notFound } from 'next/navigation'
import { AutoRefresh } from '@/components/AutoRefresh'
import { BloqueEliminatoria } from '@/components/BloqueEliminatoria'
import { cargarCategorias } from '@/lib/categorias'
import { cargarEliminatoria } from '@/lib/eliminatoria'
import { rutaCategoria } from '@/lib/rutas'

export async function generateMetadata({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const categoria = (await cargarCategorias()).find((c) => c.clave === `${disciplina}/${genero}`)
  return { title: `Eliminatoria ${categoria?.texto ?? ''} · Olimpiadas 2026`.replace('  ', ' ') }
}

export default async function EliminatoriaCompeticion({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const categoria = (await cargarCategorias()).find((c) => c.clave === `${disciplina}/${genero}`)
  if (!categoria) notFound()
  const datos = await cargarEliminatoria(categoria.disciplina, categoria.genero)
  return (
    <>
      <BloqueEliminatoria datos={datos} titulo={categoria.texto} href={rutaCategoria(categoria.disciplina, categoria.genero)} />
      <AutoRefresh />
    </>
  )
}
