'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'

// `prefijo`: la pestaña también queda activa en las rutas de abajo (Estadísticas en `/estadisticas/goles`).
export function Pestanas({ items }: { items: { href: string; texto: string; prefijo?: boolean }[] }) {
  const ruta = usePathname()
  return (
    <nav className="pestanas">
      {items.map((i) => (
        <Link key={i.href} href={i.href} aria-current={ruta === i.href || (i.prefijo && ruta.startsWith(`${i.href}/`)) ? 'page' : undefined}>
          {i.texto}
        </Link>
      ))}
    </nav>
  )
}
