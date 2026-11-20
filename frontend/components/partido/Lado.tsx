import Link from 'next/link'
import type { ReactNode } from 'react'
import type { Equipo } from '@/lib/api'
import { rutaPais } from '@/lib/comun/rutas'
import { Bandera } from '@/components/paises/Bandera'

// Sin equipo todavía (una semifinal o final ya programada) el lado dice «Por definir».
// `forma` es lo que va debajo del equipo (su rendimiento reciente). `enlace`: todo el lado lleva a la página del país; en la
// tarjeta de un partido no se usa, porque la tarjeta entera ya es un enlace.
export function Lado({ equipo, derecha, gana, forma, enlace }: {
  equipo: Equipo | null
  derecha?: boolean
  gana?: boolean
  forma?: ReactNode
  enlace?: boolean
}) {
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
  const contenido = (
    <>
      <Bandera pais={equipo.pais} />
      <div>
        <span className="nombre">{equipo.pais.nombre}</span>
        <span className="ciclo">{equipo.ciclo.nombre}</span>
        {forma}
      </div>
    </>
  )
  return enlace
    ? <Link href={rutaPais(equipo.pais.id)} className={`${clase} con-enlace`}>{contenido}</Link>
    : <div className={clase}>{contenido}</div>
}
