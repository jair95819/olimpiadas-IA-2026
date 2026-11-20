import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { BloqueEliminatoria } from '@/components/llaves/BloqueEliminatoria'
import { cargarEliminatoria } from '@/lib/competicion/eliminatoria'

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
