'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useEffect, useRef } from 'react'

export interface OpcionDeLink { href: string; texto: string; prefijo?: boolean }

// Un desplegable de enlaces en pastilla (el deporte o la categoría que se ve), solo en el celular: arriba de 760px sigue la fila de pestañas de
// siempre. `activa`: el `href` de la opción elegida; sin él se deduce de la ruta (como `Pestanas`). Se cierra al elegir, al tocar fuera o con Escape.
export function DesplegableDeLinks({ opciones, etiqueta, activa }: { opciones: OpcionDeLink[]; etiqueta: string; activa?: string }) {
  const ruta = usePathname()
  const caja = useRef<HTMLDetailsElement>(null)

  useEffect(() => {
    const cerrar = (e: Event) => {
      const d = caja.current
      if (!d?.open) return
      if (e instanceof KeyboardEvent ? e.key === 'Escape' : !d.contains(e.target as Node)) d.removeAttribute('open')
    }
    document.addEventListener('click', cerrar)
    document.addEventListener('keydown', cerrar)
    return () => {
      document.removeEventListener('click', cerrar)
      document.removeEventListener('keydown', cerrar)
    }
  }, [])

  const esActiva = (o: OpcionDeLink) => (activa !== undefined ? o.href === activa : ruta === o.href || (!!o.prefijo && ruta.startsWith(`${o.href}/`)))
  const elegida = opciones.find(esActiva)
  return (
    <details ref={caja} className="filtro-desplegable centrado solo-celular">
      <summary className="filtro-pastilla">{elegida?.texto ?? etiqueta}</summary>
      <nav className="filtro-opciones" aria-label={etiqueta}>
        {opciones.map((o) => (
          <Link key={o.href} href={o.href} className="filtro-opcion" aria-current={esActiva(o) ? 'page' : undefined} onClick={() => caja.current?.removeAttribute('open')}>
            {o.texto}
          </Link>
        ))}
      </nav>
    </details>
  )
}
