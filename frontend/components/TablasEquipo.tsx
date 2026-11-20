import type { Fase, Fila, FilaFutbol, FilaVoley } from '@/lib/api'
import { TablaPosiciones } from './TablaPosiciones'

export interface TablaDeGrupo { fase: Fase; filas: Fila<FilaFutbol | FilaVoley>[] | null }

// La tabla del grupo en que juega el equipo, con su fila resaltada.
export function TablasEquipo({ tablas, destacar, clasifican }: { tablas: TablaDeGrupo[]; destacar: number; clasifican?: number }) {
  if (!tablas.length) return <p className="vacio">Aún no tiene partidos de grupo, así que no hay tabla.</p>
  return (
    <>
      {tablas.map(({ fase, filas }) => (
        <section key={fase.id}>
          <h3>{fase.nombre}</h3>
          {filas?.length ? (
            <TablaPosiciones filas={filas} deporte={fase.deporte} destacar={destacar} clasifican={clasifican} />
          ) : (
            <p className="vacio">La tabla aún no está disponible.</p>
          )}
        </section>
      ))}
    </>
  )
}
