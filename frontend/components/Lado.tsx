import type { ReactNode } from 'react'
import type { Equipo } from '@/lib/api'

// Sin equipo todavía (una semifinal o final ya programada) el lado dice «Por definir».
// `forma` es lo que va debajo del equipo (su rendimiento reciente).
export function Lado({ equipo, derecha, gana, forma }: { equipo: Equipo | null; derecha?: boolean; gana?: boolean; forma?: ReactNode }) {
  const clase = `lado${derecha ? ' derecha' : ''}${gana ? ' gana' : ''}${equipo ? '' : ' pendiente'}`
  if (!equipo) {
    return (
      <div className={clase}>
        <span className="lado-ficha" aria-hidden="true">?</span>
        <div>
          <span className="nombre">Por definir</span>
        </div>
      </div>
    )
  }
  return (
    <div className={clase}>
      {equipo.pais.bandera_url && <img src={equipo.pais.bandera_url} alt="" />}
      <div>
        <span className="nombre">{equipo.pais.nombre}</span>
        <span className="ciclo">{equipo.ciclo.nombre}</span>
        {forma}
      </div>
    </div>
  )
}
