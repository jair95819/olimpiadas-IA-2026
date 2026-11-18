'use client'

import Link from 'next/link'
import { useState, type ReactNode } from 'react'

// Pestañas que cambian de contenido ahí mismo, sin ir a otra página. Todos los paneles llegan ya armados desde el servidor
// (así el refresco en vivo los mantiene al día) y solo se muestra el elegido. `enlaces` son pastillas que sí llevan a otra página.
export function PestanasEquipo({ paneles, enlaces = [] }: {
  paneles: { clave: string; titulo: string; contenido: ReactNode }[]
  enlaces?: { href: string; texto: string }[]
}) {
  const [activa, setActiva] = useState(paneles[0]?.clave)
  return (
    <>
      <div className="enlaces">
        {paneles.map((p) => (
          <button key={p.clave} type="button" aria-pressed={activa === p.clave} onClick={() => setActiva(p.clave)}>
            {p.titulo}
          </button>
        ))}
        {enlaces.map((l) => <Link key={l.href} href={l.href}>{l.texto}</Link>)}
      </div>
      {paneles.map((p) => (
        <div key={p.clave} className="panel-equipo" hidden={activa !== p.clave}>{p.contenido}</div>
      ))}
    </>
  )
}
