import Link from 'next/link'
import { IconoDeporte } from '@/components/iconos/IconoDeporte'
import { cargarCategorias, type Categoria } from '@/lib/competicion/categorias'

export const metadata = { title: 'Deportes · Olimpiadas 2026' }

// Debajo de la fase: cuánto se ha jugado, o quién ganó si ya terminó.
function detalle({ etapa }: Categoria) {
  if (etapa.terminada) return etapa.campeon ? `Campeón: ${etapa.campeon.pais.nombre}` : null
  if (etapa.total === 0) return 'Por programar'
  return `${etapa.jugados} de ${etapa.total} ${etapa.total === 1 ? 'partido jugado' : 'partidos jugados'}`
}

export default async function Deportes() {
  const categorias = await cargarCategorias()

  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        <h1>Deportes</h1>
      </header>
      <div className="lamina-cuerpo">
        {categorias.length ? (
          <ul className="tarjetas">
            {categorias.map((c) => (
              <li key={c.clave}>
                <Link href={c.href} className="tarjeta">
                  <span className="tarjeta-icono"><IconoDeporte deporte={c.deporte} tamano={28} /></span>
                  <span className="tarjeta-texto">
                    <strong>{c.texto}</strong>
                    <span className="tarjeta-etapa">
                      <span className="etapa">{c.etapa.nombre}</span>
                      {c.etapa.enVivo && <span className="estado vivo">En vivo</span>}
                    </span>
                    {detalle(c) && <small>{detalle(c)}</small>}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <p className="vacio">Aún no hay deportes registrados.</p>
        )}
      </div>
      <footer className="lamina-pie">Olimpiadas 2026</footer>
    </div>
  )
}
