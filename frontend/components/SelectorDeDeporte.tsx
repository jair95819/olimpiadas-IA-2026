'use client'

import { useEffect, useRef, useState, type ReactNode } from 'react'

// Un país juega varios deportes y solo se ve uno a la vez. Se elige en una lista de pastillas (pantalla ancha) o, en el celular (bajo 760px), en
// un desplegable. Todos los bloques llegan ya armados desde el servidor y solo se muestra el elegido, así el refresco en vivo los mantiene al día.
// Con un solo deporte no hay selector.
export function SelectorDeDeporte({ bloques }: { bloques: { clave: string; texto: string; contenido: ReactNode }[] }) {
  const [activa, setActiva] = useState(bloques[0]?.clave)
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

  const elegir = (clave: string) => {
    setActiva(clave)
    caja.current?.removeAttribute('open')
  }
  const elegida = bloques.find((b) => b.clave === activa) ?? bloques[0]
  return (
    <>
      {bloques.length > 1 && (
        <>
          <div className="selector-deporte solo-escritorio" role="group" aria-label="Deporte">
            {bloques.map((b) => (
              <button key={b.clave} type="button" aria-pressed={activa === b.clave} onClick={() => elegir(b.clave)}>{b.texto}</button>
            ))}
          </div>
          <details ref={caja} className="filtro-desplegable centrado solo-celular">
            <summary className="filtro-pastilla">{elegida?.texto}</summary>
            <nav className="filtro-opciones" aria-label="Deporte">
              {bloques.map((b) => (
                <button key={b.clave} type="button" className="filtro-opcion" aria-current={activa === b.clave ? 'page' : undefined} onClick={() => elegir(b.clave)}>
                  {b.texto}
                </button>
              ))}
            </nav>
          </details>
        </>
      )}
      {bloques.map((b) => (
        <div key={b.clave} hidden={activa !== b.clave}>{b.contenido}</div>
      ))}
    </>
  )
}
