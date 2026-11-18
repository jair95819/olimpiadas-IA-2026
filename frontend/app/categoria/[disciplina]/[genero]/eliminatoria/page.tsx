import { AutoRefresh } from '@/components/AutoRefresh'
import { BloqueEliminatoria } from '@/components/BloqueEliminatoria'
import { cargarEliminatoria } from '@/lib/eliminatoria'

export default async function EliminatoriaCategoria({ params }: { params: Promise<{ disciplina: string; genero: string }> }) {
  const { disciplina, genero } = await params
  const datos = await cargarEliminatoria(disciplina, genero)
  return (
    <>
      <BloqueEliminatoria datos={datos} />
      <AutoRefresh />
    </>
  )
}
