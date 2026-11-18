import { CRITERIOS_REINADO } from '@/lib/reinado'

export const metadata = { title: 'Reinado · Olimpiadas 2026' }

// `tema-reinado` le avisa a globals.css que cambie los tokens a rosa (barra y fondo incluidos).
export default function Reinado() {
  return (
    <div className="tema-reinado">
      <section className="banda banda-inicio reinado-portada">
        <h1>Reinado <span>2026</span></h1>
        <p>Una de las actividades centrales de las Olimpiadas, donde se evaluarán diferentes capacidades de las participantes.</p>
      </section>

      <section className="banda banda-fin reinado-criterios">
        <h2>¿Cómo se evalúa?</h2>
        <ul className="criterios">
          {CRITERIOS_REINADO.map((c) => (
            <li key={c.nombre}>
              <span className="criterio-nombre">{c.nombre}</span>
              <span className="criterio-peso">{c.peso} %</span>
              <span className="criterio-barra" aria-hidden="true"><i style={{ width: `${c.peso}%` }} /></span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  )
}
