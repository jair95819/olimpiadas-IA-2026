import Link from 'next/link'
import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { PartidoCard } from '@/components/partido/PartidoCard'
import { api } from '@/lib/api'

export default async function Inicio() {
  const [enVivo, programados] = await Promise.all([
    api.partidos({ estado: 'en_vivo' }),
    api.partidos({ estado: 'programado' }),
  ])

  // Fondos como en el póster: claro con formas, banda verde oscura, banda azulada.
  return (
    <>
      <section className="banda banda-inicio hero">
        <div className="hero-interior">
          <p>Una celebración que nos reúne como carrera…</p>
          <h1>Olimpiadas <span>Ingeniería Ambiental</span></h1>
          <img className="hero-trofeo" src="/brand/trofeo.webp" alt="" width={360} height={633} />
        </div>
      </section>

      <section className="banda banda-bosque">
        <h2>En vivo</h2>
        {enVivo.length ? (
          <div className="rejilla">{enVivo.map((p) => <PartidoCard key={p.id} partido={p} conDeporte />)}</div>
        ) : (
          <p className="vacio">No hay partidos en vivo ahora.</p>
        )}
      </section>

      <section className="banda banda-azul banda-fin">
        <h2>Próximos partidos</h2>
        {programados.length ? (
          <>
            <div className="rejilla">{programados.slice(0, 3).map((p) => <PartidoCard key={p.id} partido={p} conDeporte />)}</div>
            <Link href="/cronograma" className="ver-todos">Ver todos</Link>
          </>
        ) : (
          <p className="vacio">No hay partidos programados.</p>
        )}
      </section>

      <AutoRefresh />
    </>
  )
}
