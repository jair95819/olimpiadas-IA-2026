'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { useEffect, useRef, useState } from 'react'

// Cada sección es un enlace; `rutas` son los prefijos que la dejan marcada como activa.
const SECCIONES = [
  { href: '/deportes', texto: 'Deportes', rutas: ['/deportes', '/categoria'], clase: '' },
  { href: '/paises', texto: 'Países', rutas: ['/paises'], clase: '' },
  { href: '/eliminatoria', texto: 'Eliminatoria', rutas: ['/eliminatoria'], clase: '' },
  { href: '/eventos', texto: 'Eventos', rutas: ['/eventos'], clase: '' },
  // Reinado va junto a Eventos.
  { href: '/reinado', texto: 'Reinado', rutas: ['/reinado'], clase: ' reinado' },
]
const activa = (ruta: string, rutas: string[]) => rutas.some((r) => ruta === r || ruta.startsWith(`${r}/`))

// Escritorio: enlaces en la barra. Celular: botón de hamburguesa que abre un cajón lateral con los mismos enlaces.
// El cajón abierto se recuerda junto con la ruta en que se abrió: al navegar deja de coincidir y se cierra solo.
export function Navegacion() {
  const ruta = usePathname()
  const [cajon, setCajon] = useState<string | null>(null)
  const cajonRef = useRef<HTMLElement>(null)
  const burger = useRef<HTMLButtonElement>(null)
  const abierto = cajon === ruta

  // Un enlace a la misma ruta no cambia `ruta`, así que también se cierra con el clic.
  const cerrar = (devolverFoco = false) => {
    setCajon(null)
    if (devolverFoco) burger.current?.focus()
  }

  useEffect(() => {
    if (!abierto) return
    const cajonEl = cajonRef.current
    const overflowAnterior = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    cajonEl?.querySelector<HTMLElement>('[data-cerrar]')?.focus()

    const tecla = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { setCajon(null); burger.current?.focus(); return }
      if (e.key !== 'Tab' || !cajonEl) return
      // El foco no sale del cajón mientras está abierto.
      const f = [...cajonEl.querySelectorAll<HTMLElement>('a[href], button')]
      const primero = f[0]
      const ultimo = f[f.length - 1]
      if (e.shiftKey && document.activeElement === primero) { e.preventDefault(); ultimo.focus() }
      else if (!e.shiftKey && document.activeElement === ultimo) { e.preventDefault(); primero.focus() }
    }
    // Si la ventana se ensancha hasta el modo escritorio, el cajón sobra.
    const ancho = window.matchMedia('(min-width: 900px)')
    const alCambiar = () => { if (ancho.matches) setCajon(null) }

    document.addEventListener('keydown', tecla)
    ancho.addEventListener('change', alCambiar)
    return () => {
      document.body.style.overflow = overflowAnterior
      document.removeEventListener('keydown', tecla)
      ancho.removeEventListener('change', alCambiar)
    }
  }, [abierto])

  return (
    <>
      <nav className="menu" aria-label="Secciones">
        {SECCIONES.map((s) => (
          <Link key={s.href} href={s.href} className={`menu-enlace${s.clase}`} aria-current={activa(ruta, s.rutas) ? 'page' : undefined}>
            {s.texto}
          </Link>
        ))}
      </nav>

      <button
        ref={burger}
        type="button"
        className="burger"
        aria-label="Abrir menú"
        aria-expanded={abierto}
        aria-controls="cajon"
        onClick={() => setCajon(ruta)}
      >
        <span /><span /><span />
      </button>

      {abierto && (
        <>
          <div className="cajon-fondo" onClick={() => cerrar()} />
          <aside id="cajon" ref={cajonRef} className="cajon" role="dialog" aria-modal="true" aria-label="Menú">
            <div className="cajon-cabecera">
              <span>Menú</span>
              <button type="button" className="cajon-cerrar" data-cerrar aria-label="Cerrar menú" onClick={() => cerrar(true)} />
            </div>
            <nav className="cajon-nav" aria-label="Secciones">
              {SECCIONES.map((s) => (
                <Link
                  key={s.href}
                  href={s.href}
                  className={`cajon-enlace${s.clase}`}
                  aria-current={activa(ruta, s.rutas) ? 'page' : undefined}
                  onClick={() => cerrar()}
                >
                  {s.texto}
                </Link>
              ))}
            </nav>
          </aside>
        </>
      )}
    </>
  )
}
