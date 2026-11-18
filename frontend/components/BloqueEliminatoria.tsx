import type { Eliminatoria } from '@/lib/eliminatoria'
import { Llaves } from './Llaves'
import { PartidoCard } from './PartidoCard'

// Llaves (o la final, si es un partido único) si la competición las tiene; si no, los partidos de sus fases de eliminatoria.
export function BloqueEliminatoria({ datos, titulo }: { datos: Eliminatoria; titulo?: string }) {
  if (datos.llaves) return <Llaves llaves={datos.llaves} titulo={titulo} />
  if (datos.otras.length) {
    return (
      <div className="grupos">
        {datos.otras.map(({ fase, partidos }) => (
          <section key={fase.id} className="grupo">
            <h2>{fase.nombre}</h2>
            <div className="partidos">{partidos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
          </section>
        ))}
      </div>
    )
  }
  return <p className="vacio">Aún no hay cruces definidos.</p>
}
