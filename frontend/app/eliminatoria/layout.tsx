import type { ReactNode } from 'react'
import { Pestanas } from '@/components/Pestanas'
import { cargarCategorias } from '@/lib/categorias'

// Cada competición tiene su propia eliminatoria: fútbol masculino y femenino se juegan aparte, así que van en pestañas.
export default async function EliminatoriaLayout({ children }: { children: ReactNode }) {
  const categorias = await cargarCategorias()
  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        <h1>Eliminatoria</h1>
        {categorias.length > 0 && <Pestanas items={categorias.map((c) => ({ href: `/eliminatoria/${c.clave}`, texto: c.texto }))} />}
      </header>
      <div className="lamina-cuerpo">{children}</div>
      <footer className="lamina-pie">Olimpiadas 2026</footer>
    </div>
  )
}
