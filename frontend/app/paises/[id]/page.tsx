import Link from 'next/link'
import { notFound } from 'next/navigation'
import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { NombreDeporte } from '@/components/navegacion/Enlaces'
import { Forma } from '@/components/partido/Forma'
import { PestanasEquipo } from '@/components/paises/PestanasEquipo'
import { SelectorDeDeporte } from '@/components/navegacion/SelectorDeDeporte'
import { ResultadosEquipo } from '@/components/partido/ResultadosEquipo'
import { TablaPlantel } from '@/components/tablas/TablaPlantel'
import { TablasEquipo } from '@/components/tablas/TablasEquipo'
import { api, type EquipoDetalle, type FilaFutbol, type FilaVoley } from '@/lib/api'
import { clasifican } from '@/lib/competicion/clasifican'
import { GENERO } from '@/lib/comun/formato'
import { rachaDe } from '@/lib/partido/forma'
import { Bandera } from '@/components/paises/Bandera'

// Un país con un bloque por cada deporte en que juega; se ve uno a la vez y el deporte se elige en una lista (o, en el celular, en un desplegable).
// Cada bloque tiene pestañas que cambian ahí mismo:
// Jugadores, Resultados y Tablas; solo la eliminatoria, que es de toda la competición, lleva a otra página.
export default async function Pais({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const [equipos, disciplinas, fases, partidos] = await Promise.all([api.equipos(), api.disciplinas(), api.fases(), api.partidos()])
  const propios = equipos.filter((e) => String(e.pais.id) === id)
  if (!propios.length) notFound()

  const { pais, ciclo } = propios[0]
  const detalles = (await Promise.all(propios.map((e) => api.equipo(e.id)))).filter((e): e is EquipoDetalle => e !== null)

  const suyos = (e: EquipoDetalle) => partidos.filter((p) => p.equipo_a?.id === e.id || p.equipo_b?.id === e.id)
  // Tabla de cada grupo donde juega algún equipo del país: una petición por grupo.
  const grupos = fases.filter((f) => f.tipo === 'grupo' && detalles.some((e) => suyos(e).some((p) => p.fase_grupo.id === f.id)))
  const tablas = new Map(
    await Promise.all(grupos.map(async (f) => [f.id, await api.posiciones<FilaFutbol | FilaVoley>(f.id)] as const)),
  )

  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        <Link href="/paises" className="volver">← Todos los países</Link>
        <Bandera pais={pais} className="bandera" />
        <h1>{pais.nombre}</h1>
        <p className="ciclo">{ciclo.nombre}</p>
      </header>

      <div className="lamina-cuerpo">
        <SelectorDeDeporte
          bloques={detalles.map((e) => {
            const disciplina = disciplinas.find((d) => d.id === e.disciplina)
            const delGrupo = grupos.filter((f) => f.disciplina === e.disciplina && f.genero === e.genero && suyos(e).some((p) => p.fase_grupo.id === f.id))
            // Sin fase de grupos (el partido único del fútbol femenino, llamado «Final») no hay tabla que enseñar.
            const conGrupos = fases.some((f) => f.disciplina === e.disciplina && f.genero === e.genero && f.tipo === 'grupo')
            const propias = fases.filter((f) => f.disciplina === e.disciplina && f.genero === e.genero)
            const paneles = [
              {
                clave: 'jugadores',
                titulo: 'Jugadores',
                contenido: e.jugadores.length && disciplina
                  ? <TablaPlantel jugadores={e.jugadores} deporte={disciplina.tipo} />
                  : <p className="vacio">Aún no hay jugadores registrados.</p>,
              },
              { clave: 'resultados', titulo: 'Resultados', contenido: <ResultadosEquipo partidos={suyos(e)} fases={propias} /> },
              ...(conGrupos
                ? [{
                    clave: 'tablas',
                    titulo: 'Tablas',
                    contenido: <TablasEquipo tablas={delGrupo.map((f) => ({ fase: f, filas: tablas.get(f.id) ?? null }))} destacar={e.id} clasifican={disciplina ? clasifican(disciplina.tipo, propias) : 0} />,
                  }]
                : []),
            ]
            const texto = `${disciplina?.nombre} ${GENERO[e.genero].toLowerCase()}`
            return {
              clave: String(e.id),
              texto,
              contenido: (
                <div className="grupos anchos">
                  <section className="grupo">
                    <h2><NombreDeporte disciplina={e.disciplina} genero={e.genero}>{texto}</NombreDeporte></h2>
                    <p className="forma-linea">Últimos partidos <Forma racha={rachaDe(e.id, partidos)} /></p>
                    <PestanasEquipo
                      paneles={paneles}
                      enlaces={[{ href: `/eliminatoria/${e.disciplina}/${e.genero}`, texto: 'Eliminatoria' }]}
                    />
                  </section>
                </div>
              ),
            }
          })}
        />
      </div>
      <footer className="lamina-pie">{pais.nombre} · Olimpiadas 2026</footer>
      <AutoRefresh />
    </div>
  )
}
