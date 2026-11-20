import Link from 'next/link'
import type { ReactNode } from 'react'
import type { Equipo, Pais } from '@/lib/api'
import { rutaCategoria, rutaPais } from '@/lib/comun/rutas'

// Todo nombre de país o de deporte lleva a su página, salvo dentro de la tarjeta de un partido (que ya es un enlace al
// partido: un enlace dentro de otro no es válido). Estos tres componentes son el único lugar donde se arma ese enlace.

export function NombrePais({ pais }: { pais: Pais }) {
  return <Link href={rutaPais(pais.id)} className="enlace-texto">{pais.nombre}</Link>
}

/** El nombre del país del equipo, o «Por definir» si aún no hay equipo. */
export function NombreEquipo({ equipo }: { equipo: Equipo | null }) {
  return equipo ? <NombrePais pais={equipo.pais} /> : <>Por definir</>
}

export function NombreDeporte({ disciplina, genero, children, className = 'enlace-texto' }: {
  disciplina: number | string
  genero: string
  children: ReactNode
  className?: string
}) {
  return <Link href={rutaCategoria(disciplina, genero)} className={className}>{children}</Link>
}
