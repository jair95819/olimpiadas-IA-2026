import Link from 'next/link'
import type { Eliminatoria } from '@/lib/competicion/eliminatoria'
import { Llaves } from './Llaves'
import { PartidoCard } from '@/components/partido/PartidoCard'

// Llaves (o la final, si es un partido único) si la competición las tiene; si no, los partidos de sus fases de eliminatoria.
// Si el deporte tiene fase de grupos, hay un botón «Ver grupos» que lleva a sus tablas.
export function BloqueEliminatoria({ datos, titulo, href }: { datos: Eliminatoria; titulo?: string; href?: string }) {
  if (datos.llaves) return <Llaves llaves={datos.llaves} titulo={titulo} href={href} hrefGrupos={datos.hrefGrupos} />
  if (datos.otras.length) {
    return (
      <>
        {datos.hrefGrupos && (
          <div className="acciones-bloque">
            <Link href={datos.hrefGrupos} className="cartel-boton">Ver grupos</Link>
          </div>
        )}
        <div className="grupos">
          {datos.otras.map(({ fase, partidos }) => (
            <section key={fase.id} className="grupo">
              <h2>{fase.nombre}</h2>
              <div className="partidos">{partidos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
            </section>
          ))}
        </div>
      </>
    )
  }
  return <p className="vacio">Aún no hay cruces definidos.</p>
}
