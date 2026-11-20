import { redirect } from 'next/navigation'
import { cargarCategorias } from '@/lib/competicion/categorias'

export const metadata = { title: 'Eliminatoria · Olimpiadas 2026' }

// Sin competición elegida se abre la primera.
export default async function Eliminatoria() {
  const [primera] = await cargarCategorias()
  if (primera) redirect(`/eliminatoria/${primera.clave}`)
  return <p className="vacio">Aún no hay deportes registrados.</p>
}
