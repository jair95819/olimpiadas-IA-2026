import Link from 'next/link'
import { notFound } from 'next/navigation'
import { Forma } from '@/components/Forma'
import { api, type EquipoDetalle } from '@/lib/api'
import { GENERO } from '@/lib/formato'
import { rachaDe } from '@/lib/forma'

export default async function Pais({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const [equipos, disciplinas, fases, partidos] = await Promise.all([api.equipos(), api.disciplinas(), api.fases(), api.partidos()])
  const propios = equipos.filter((e) => String(e.pais.id) === id)
  if (!propios.length) notFound()

  const { pais, ciclo } = propios[0]
  const detalles = (await Promise.all(propios.map((e) => api.equipo(e.id)))).filter((e): e is EquipoDetalle => e !== null)

  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        {pais.bandera_url && <img className="bandera" src={pais.bandera_url} alt="" />}
        <h1>{pais.nombre}</h1>
        <p className="ciclo">{ciclo.nombre}</p>
        <nav className="pestanas">
          <Link href="/paises">← Todos los países</Link>
        </nav>
      </header>

      <div className="lamina-cuerpo">
        <div className="grupos">
          {detalles.map((e) => {
            const disciplina = disciplinas.find((d) => d.id === e.disciplina)
            const base = `/paises/${id}/${e.id}`
            // Sin fase de grupos (el partido único del fútbol femenino, llamado «Final») no hay tabla que enseñar.
            const conGrupos = fases.some((f) => f.disciplina === e.disciplina && f.genero === e.genero && f.tipo === 'grupo')
            return (
              <section key={e.id} className="grupo">
                <h2>{disciplina?.nombre} {GENERO[e.genero].toLowerCase()}</h2>
                <p className="forma-linea">Últimos partidos <Forma racha={rachaDe(e.id, partidos)} /></p>
                <span className="enlaces">
                  <Link href={`${base}/resultados`}>Resultados</Link>
                  {conGrupos && <Link href={`${base}/tablas`}>Tablas</Link>}
                  <Link href={`/eliminatoria/${e.disciplina}/${e.genero}`}>Eliminatoria</Link>
                </span>
                {e.jugadores.length ? (
                  <ul className="lista">
                    {e.jugadores.map((j) => (
                      <li key={j.id}>
                        <span>{j.dorsal ?? '–'}</span>
                        <span>{j.nombre}</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="vacio">Aún no hay jugadores registrados.</p>
                )}
              </section>
            )
          })}
        </div>
      </div>
      <footer className="lamina-pie">{pais.nombre} · Olimpiadas 2026</footer>
    </div>
  )
}
