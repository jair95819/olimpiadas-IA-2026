'use client'

import { useState, type ReactNode } from 'react'

export interface BloqueDeFase { titulo?: string; final?: boolean; cruces: ReactNode[] }
export interface FaseDeLlaves { clave: string; nombre: string; bloques: BloqueDeFase[] }

// Las llaves en el celular, una fase a la vez (como las de la FIFA): botones de fase arriba y, debajo, solo los cruces de la elegida. En «Final»
// va la final y, debajo, el tercer puesto. Los cruces llegan armados desde el servidor y solo se muestra la fase elegida, así el refresco en vivo
// los mantiene al día. `accion` es lo que va sobre los botones (el enlace «Ver grupos»).
export function LlavesPorFase({ fases, activa, accion }: { fases: FaseDeLlaves[]; activa: string; accion?: ReactNode }) {
  const [clave, setClave] = useState(activa)
  return (
    <div className="llave-movil">
      {accion && <div className="llave-accion">{accion}</div>}
      <div className="llave-chips">
        {fases.map((f) => (
          <button key={f.clave} type="button" aria-pressed={clave === f.clave} onClick={() => setClave(f.clave)}>{f.nombre}</button>
        ))}
      </div>
      {fases.map((f) => (
        <section key={f.clave} className="llave-fase" aria-label={f.nombre} hidden={clave !== f.clave}>
          {f.bloques.map((b, i) => (
            <div key={i} className="llave-bloque">
              {b.titulo && <h3 className={`llave-titulo${b.final ? ' es-final' : ''}`}>{b.titulo}</h3>}
              {b.cruces}
            </div>
          ))}
        </section>
      ))}
    </div>
  )
}
