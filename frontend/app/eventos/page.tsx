import Link from 'next/link'
import { cargarCategorias } from '@/lib/categorias'
import { CRITERIOS_REINADO } from '@/lib/reinado'

export const metadata = { title: 'Eventos · Olimpiadas 2026' }

export default async function Eventos() {
  const categorias = await cargarCategorias()

  return (
    <>
      <header className="banda banda-inicio eventos-cabecera">
        <h1>¿Qué hemos <span>preparado?</span></h1>
      </header>

      <div className="banda banda-fin banda-hielo">
        <div className="actividades">
          <article className="actividad ancha">
            <span className="actividad-num" aria-hidden="true">01</span>
            <h2>Competencias deportivas</h2>
            <p>Una jornada de competencia e integración a través de:</p>
            {categorias.length > 0 && (
              <ul className="chips">
                {categorias.map((c) => (
                  <li key={c.clave}><Link href={c.href}>{c.texto}</Link></li>
                ))}
              </ul>
            )}
          </article>

          <article className="actividad">
            <span className="actividad-num" aria-hidden="true">02</span>
            <h2>Gymkana</h2>
            <p>
              Retos y dinámicas pensadas para poner a prueba la coordinación, estrategia, trabajo en equipo y{' '}
              <em>participación docente</em>.
            </p>
          </article>

          <article className="actividad">
            <span className="actividad-num" aria-hidden="true">03</span>
            <h2>Reinado</h2>
            <p>
              Una de las <em>actividades centrales</em>, donde se evaluarán diferentes capacidades de las participantes.
            </p>
            <ul className="criterios-mini">
              {CRITERIOS_REINADO.map((c) => <li key={c.nombre}>{c.nombre} — {c.peso} %</li>)}
            </ul>
            <Link href="/reinado" className="boton-rosa">Ver reinado</Link>
          </article>
        </div>
      </div>
    </>
  )
}
