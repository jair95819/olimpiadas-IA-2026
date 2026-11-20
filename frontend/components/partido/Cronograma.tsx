import { diaLargo, hora } from '@/lib/comun/formato'
import type { Dia } from '@/lib/partido/cronograma'
import { PartidoCard } from './PartidoCard'

// Partidos por día y, dentro del día, por hora: la hora a la izquierda y las tarjetas se reparten el ancho que queda.
// Los que empiezan en el mismo instante van lado a lado, con la etiqueta «N en simultáneo».
export function Cronograma({ dias }: { dias: Dia[] }) {
  return (
    <>
      {dias.map((dia) => (
        <section key={dia.clave} className="grupo">
          <h2>{diaLargo(dia.instante)}</h2>
          {dia.franjas.map((franja) => (
            <div key={franja.instante} className="franja">
              <h3 className="franja-hora">
                {hora(franja.instante)}
                {franja.partidos.length > 1 && <span className="etapa">{franja.partidos.length} en simultáneo</span>}
              </h3>
              <div className="partidos">
                {franja.partidos.map((p) => <PartidoCard key={p.id} partido={p} conDeporte />)}
              </div>
            </div>
          ))}
        </section>
      ))}
    </>
  )
}
