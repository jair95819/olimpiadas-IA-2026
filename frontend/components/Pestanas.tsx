'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'

export function Pestanas({ items }: { items: { href: string; texto: string }[] }) {
  const ruta = usePathname()
  return (
    <nav className="pestanas">
      {items.map((i) => (
        <Link key={i.href} href={i.href} aria-current={ruta === i.href ? 'page' : undefined}>
          {i.texto}
        </Link>
      ))}
    </nav>
  )
}
