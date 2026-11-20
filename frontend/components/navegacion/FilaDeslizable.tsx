'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'

// Una fila de pastillas siempre en una sola línea: si no caben se desliza a los lados, el borde se desvanece hacia donde hay más y una flecha tenue
// lo avisa (la flecha también se puede tocar). Si caben, quedan centradas. Lo elegido (`aria-current` o `aria-pressed`) queda a la vista al cargar y
// cada vez que cambia `activa`. `className` es de la fila (por ejemplo `pestanas` o `enlaces`); `rol` es su rol, si hace falta (`navigation`).
export function FilaDeslizable({ children, className, activa, rol }: { children: ReactNode; className?: string; activa?: string; rol?: string }) {
  const fila = useRef<HTMLDivElement>(null)
  const [mas, setMas] = useState({ izq: false, der: false })

  useEffect(() => {
    const nav = fila.current
    if (!nav) return
    const medir = () => setMas({ izq: nav.scrollLeft > 4, der: nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4 })
    const elegida = nav.querySelector<HTMLElement>('[aria-current="page"], [aria-pressed="true"]')
    if (elegida) nav.scrollTo({ left: elegida.offsetLeft - (nav.clientWidth - elegida.offsetWidth) / 2 })
    medir()
    nav.addEventListener('scroll', medir, { passive: true })
    window.addEventListener('resize', medir)
    // Una fila que llega oculta (el bloque de otro deporte) se mide cuando por fin se ve.
    const observador = new ResizeObserver(medir)
    observador.observe(nav)
    return () => {
      nav.removeEventListener('scroll', medir)
      window.removeEventListener('resize', medir)
      observador.disconnect()
    }
  }, [activa])

  const paso = (direccion: number) => fila.current?.scrollBy({ left: direccion * fila.current.clientWidth * 0.6, behavior: 'smooth' })
  return (
    <div className={`desliza${mas.izq ? ' mas-izq' : ''}${mas.der ? ' mas-der' : ''}`}>
      <button type="button" className="desliza-flecha izq" aria-label="Ver las opciones anteriores" tabIndex={-1} onClick={() => paso(-1)} />
      <div ref={fila} role={rol} className={`fila-desliza${className ? ` ${className}` : ''}`}>{children}</div>
      <button type="button" className="desliza-flecha der" aria-label="Ver más opciones" tabIndex={-1} onClick={() => paso(1)} />
    </div>
  )
}
