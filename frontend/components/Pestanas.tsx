'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { FilaDeslizable } from './FilaDeslizable'

// `prefijo`: la pestaña también queda activa en las rutas de abajo (Estadísticas en `/estadisticas/goles`).
// `soloEscritorio`: en el celular se oculta (un `DesplegableDeLinks` ocupa su lugar).
// `deslizable`: siempre en una sola fila; si no caben se desliza a los lados (`FilaDeslizable`).
export function Pestanas({ items, soloEscritorio, deslizable }: {
  items: { href: string; texto: string; prefijo?: boolean }[]
  soloEscritorio?: boolean
  deslizable?: boolean
}) {
  const ruta = usePathname()
  const enlaces = items.map((i) => (
    <Link key={i.href} href={i.href} aria-current={ruta === i.href || (i.prefijo && ruta.startsWith(`${i.href}/`)) ? 'page' : undefined}>
      {i.texto}
    </Link>
  ))
  if (deslizable) return <FilaDeslizable className="pestanas" rol="navigation" activa={ruta}>{enlaces}</FilaDeslizable>
  return <nav className={`pestanas${soloEscritorio ? ' solo-escritorio' : ''}`}>{enlaces}</nav>
}
