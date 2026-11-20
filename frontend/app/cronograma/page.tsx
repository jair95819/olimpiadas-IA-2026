import Link from 'next/link'
import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { Cronograma } from '@/components/partido/Cronograma'
import { DesplegableDeLinks } from '@/components/navegacion/DesplegableDeLinks'
import { api, type Partido } from '@/lib/api'
import { cargarCategorias } from '@/lib/competicion/categorias'
import { agruparPorHora } from '@/lib/partido/cronograma'

export const metadata = { title: 'Cronograma · Olimpiadas 2026' }

// Todos los partidos, de todos los deportes: los que se juegan ahora, los que vienen y los ya jugados.
// Los chips filtran por deporte y categoría (`?disciplina=1&genero=masculino`); el filtro vive en la dirección, sin estado en el navegador.
// En el celular los chips son un desplegable.
export default async function PaginaCronograma({ searchParams }: { searchParams: Promise<{ disciplina?: string; genero?: string }> }) {
  const { disciplina, genero } = await searchParams
  const filtrado = !!disciplina && !!genero
  const [categorias, partidos] = await Promise.all([
    cargarCategorias(),
    api.partidos(filtrado ? { disciplina, genero } : undefined),
  ])

  const por = (estado: Partido['estado']) => partidos.filter((p) => p.estado === estado)
  const secciones = [
    { titulo: 'En vivo', dias: agruparPorHora(por('en_vivo')) },
    { titulo: 'Próximos', dias: agruparPorHora(por('programado')) },
    { titulo: 'Finalizados', dias: agruparPorHora(por('finalizado'), 'desc') },
  ].filter((s) => s.dias.length)

  const hrefDe = (c: { disciplina: number | string; genero: string }) => `/cronograma?disciplina=${c.disciplina}&genero=${c.genero}`
  const activa = filtrado ? hrefDe({ disciplina: disciplina!, genero: genero! }) : '/cronograma'
  return (
    <div className="lamina">
      <header className="lamina-cabecera">
        <h1>Cronograma</h1>
        {categorias.length > 0 && (
          <DesplegableDeLinks
            etiqueta="Filtrar por deporte"
            activa={activa}
            opciones={[{ href: '/cronograma', texto: 'Todos los deportes' }, ...categorias.map((c) => ({ href: hrefDe(c), texto: c.texto }))]}
          />
        )}
        {categorias.length > 0 && (
          <nav className="pestanas solo-escritorio" aria-label="Filtrar por deporte">
            <Link href="/cronograma" aria-current={filtrado ? undefined : 'page'}>Todos</Link>
            {categorias.map((c) => (
              <Link
                key={c.clave}
                href={`/cronograma?disciplina=${c.disciplina}&genero=${c.genero}`}
                aria-current={filtrado && String(c.disciplina) === disciplina && c.genero === genero ? 'page' : undefined}
              >
                {c.texto}
              </Link>
            ))}
          </nav>
        )}
      </header>
      <div className="lamina-cuerpo cronograma">
        {secciones.length === 0 && <p className="vacio">{filtrado ? 'Aún no hay partidos en esta categoría.' : 'Aún no hay partidos.'}</p>}
        {secciones.map((s) => (
          <section key={s.titulo} className="cronograma-seccion">
            <h2 className="cronograma-titulo">{s.titulo}</h2>
            <Cronograma dias={s.dias} />
          </section>
        ))}
      </div>
      <footer className="lamina-pie">Olimpiadas 2026</footer>
      <AutoRefresh />
    </div>
  )
}
