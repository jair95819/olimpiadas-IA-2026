import Link from 'next/link'
import { api, type Equipo } from '@/lib/api'
import { Bandera } from '@/components/paises/Bandera'

export const metadata = { title: 'Países · Olimpiadas 2026' }

export default async function Paises() {
  const equipos = await api.equipos()

  // Cada país es un ciclo: un solo equipo de cada país basta para tener su nombre, bandera y ciclo.
  const porPais = new Map<number, Equipo>()
  for (const e of equipos) if (!porPais.has(e.pais.id)) porPais.set(e.pais.id, e)
  const paises = [...porPais.values()].sort((a, b) => a.ciclo.numero_orden - b.ciclo.numero_orden)

  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        <h1>Países</h1>
      </header>
      <div className="lamina-cuerpo">
        {paises.length ? (
          <ul className="tarjetas">
            {paises.map(({ pais, ciclo }) => (
              <li key={pais.id}>
                <Link href={`/paises/${pais.id}`} className="tarjeta">
                  <Bandera pais={pais} />
                  <span>
                    <strong>{pais.nombre}</strong>
                    <small>{ciclo.nombre}</small>
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="vacio">Aún no hay países registrados.</p>
        )}
      </div>
      <footer className="lamina-pie">Olimpiadas 2026</footer>
    </div>
  )
}
