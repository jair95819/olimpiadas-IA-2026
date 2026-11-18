import type { Equipo } from '@/lib/api'

export function Lado({ equipo, derecha, gana }: { equipo: Equipo; derecha?: boolean; gana?: boolean }) {
  return (
    <div className={`lado${derecha ? ' derecha' : ''}${gana ? ' gana' : ''}`}>
      {equipo.pais.bandera_url && <img src={equipo.pais.bandera_url} alt="" />}
      <div>
        <span className="nombre">{equipo.pais.nombre}</span>
        <span className="ciclo">{equipo.ciclo.nombre}</span>
      </div>
    </div>
  )
}
