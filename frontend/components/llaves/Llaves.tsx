import Link from 'next/link'
import { PartidoCard } from '@/components/partido/PartidoCard'
import { faseActiva, type Llaves as DatosLlaves } from '@/lib/competicion/llaves'
import { Cartel } from './Cartel'
import { fasesDelCelular } from './CrucesMovil'
import { LlavesPorFase } from './LlavesPorFase'

// Las llaves de la eliminatoria de una categoría. En el celular (bajo 760px) se ven de una fase a la vez (`LlavesPorFase` con los cruces de
// `CrucesMovil`); desde 760px, el cartel (`Cartel`). Los cruces que no siguen la regla se muestran aparte, no se esconde nada.
// `titulo` es el nombre de la competición; con `href` lleva a la página de ese deporte. `hrefGrupos` pone el botón «Ver grupos».
export function Llaves({ llaves, titulo, href, hrefGrupos }: { llaves: DatosLlaves; titulo?: string; href?: string; hrefGrupos?: string | null }) {
  return (
    <>
      <LlavesPorFase
        fases={fasesDelCelular(llaves)}
        activa={faseActiva(llaves)}
        accion={hrefGrupos ? <Link href={hrefGrupos} className="cartel-boton">Ver grupos</Link> : undefined}
      />
      <Cartel llaves={llaves} titulo={titulo} href={href} hrefGrupos={hrefGrupos} />
      {llaves.sueltos.length > 0 && (
        <section className="grupo llaves-sueltos">
          <h2>Otros cruces de semifinal</h2>
          <div className="partidos">{llaves.sueltos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
        </section>
      )}
    </>
  )
}
