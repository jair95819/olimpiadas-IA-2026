import Link from 'next/link'
import type { Equipo, Partido } from '@/lib/api'
import { fechaHora } from '@/lib/formato'
import type { Casilla, Cruce, Llaves as DatosLlaves } from '@/lib/llaves'
import { resumen } from '@/lib/marcador'
import { NombrePais } from './Enlaces'
import { PartidoCard } from './PartidoCard'

// Lo que se muestra a la derecha del equipo: goles o sets, o W.O. si ganó por walkover.
function puntosDe(p: Partido | null, equipoId: number): string | null {
  if (!p || p.estado === 'programado') return null
  const m = resumen(p)
  if (m.a === null) return p.ganador === equipoId ? 'W.O.' : null
  return String(p.equipo_a?.id === equipoId ? m.a : m.b)
}

// La bandera en su ficha de esquinas desiguales; sin bandera, las tres primeras letras; sin equipo todavía, «?».
function Ficha({ equipo, tamano }: { equipo: Equipo | null; tamano?: 'grande' | 'campeon' }) {
  const clase = `ficha${tamano ? ` ${tamano}` : ''}${equipo ? '' : ' pendiente'}`
  if (!equipo) return <span className={clase}>?</span>
  return (
    <span className={clase}>
      {equipo.pais.bandera_url ? <img src={equipo.pais.bandera_url} alt="" /> : equipo.pais.nombre.slice(0, 3)}
    </span>
  )
}

// `enlaces`: el nombre del país lleva a su página; no cuando el cruce entero ya es el enlace a su partido.
function Fila({ casilla, partido, enlaces }: { casilla: Casilla; partido: Partido | null; enlaces: boolean }) {
  const { equipo, etiqueta } = casilla
  const puntos = equipo ? puntosDe(partido, equipo.id) : null
  const gana = !!equipo && !!partido?.ganador && partido.ganador === equipo.id
  // En un partido ya decidido, el que quedó fuera se apaga: así se ve quién avanza.
  const pierde = !!equipo && partido?.estado === 'finalizado' && !!partido.ganador && partido.ganador !== equipo.id
  return (
    <div className={`cruce-fila${gana ? ' gana' : ''}${pierde ? ' pierde' : ''}`}>
      <Ficha equipo={equipo} />
      {equipo ? (
        <span className="cruce-nombre">
          {enlaces ? <NombrePais pais={equipo.pais} /> : equipo.pais.nombre}
          <small>{[etiqueta, equipo.ciclo.nombre].filter(Boolean).join(' · ')}</small>
        </span>
      ) : (
        <span className="cruce-pendiente">{etiqueta}</span>
      )}
      {puntos !== null && <span className="cruce-puntos">{puntos}</span>}
    </div>
  )
}

function Estado({ cruce }: { cruce: Cruce }) {
  const p = cruce.partido
  if (!p) return cruce.a.equipo && cruce.b.equipo ? <span>Por programar</span> : null
  if (p.estado === 'en_vivo') return <span className="estado vivo">En vivo</span>
  if (p.estado === 'finalizado') return <span>Finalizado</span>
  return <span>{fechaHora(p.fecha_hora)}</span>
}

function CruceCard({ cruce, final }: { cruce: Cruce; final?: boolean }) {
  const clase = `cruce${final ? ' final' : ''}`
  const contenido = (
    <>
      <div className="cruce-cabecera"><span>{cruce.titulo}</span><Estado cruce={cruce} /></div>
      <Fila casilla={cruce.a} partido={cruce.partido} enlaces={!cruce.partido} />
      <Fila casilla={cruce.b} partido={cruce.partido} enlaces={!cruce.partido} />
    </>
  )
  return cruce.partido
    ? <Link href={`/partido/${cruce.partido.id}`} className={clase}>{contenido}</Link>
    : <div className={clase}>{contenido}</div>
}

// Formato del cartel de llaves del Mundial 26: tablero oscuro con el nombre de la competición, las semifinales en los
// extremos, el campeón y la final al centro y la copa abajo, saliendo del borde. En celular todo se apila.
// Un partido único (sin semifinales) es solo el centro: campeón, final y copa.
// `titulo` es el nombre de la competición; con `href` lleva a la página de ese deporte. `hrefGrupos` pone el botón «Ver grupos»
// (solo si el deporte tiene fase de grupos).
export function Llaves({ llaves, titulo, href, hrefGrupos }: { llaves: DatosLlaves; titulo?: string; href?: string; hrefGrupos?: string | null }) {
  const [izquierda, derecha] = llaves.semifinales
  const conSemis = !!izquierda && !!derecha
  return (
    <>
      <div className="cartel">
        {hrefGrupos && (
          <div className="cartel-acciones">
            <Link href={hrefGrupos} className="cartel-boton">Ver grupos</Link>
          </div>
        )}
        {titulo && (
          <header className="cartel-cabecera">
            <p>Eliminatoria · Olimpiadas 2026</p>
            <h2>{href ? <Link href={href} className="enlace-texto">{titulo}</Link> : titulo}</h2>
          </header>
        )}
        <div className={`llaves${conSemis ? '' : ' solo'}`}>
          {conSemis && <div className="llaves-semi llaves-izq"><CruceCard cruce={izquierda} /></div>}
          {conSemis && <div className="llaves-linea llaves-linea-izq" aria-hidden="true" />}
          <div className="llaves-campeon">
            <span className="campeon-titulo">Campeón</span>
            <Ficha equipo={llaves.campeon} tamano="campeon" />
            {llaves.campeon && <span className="campeon-nombre"><NombrePais pais={llaves.campeon.pais} /></span>}
          </div>
          <div className="llaves-final"><CruceCard cruce={llaves.final} final /></div>
          {llaves.tercero && <div className="llaves-tercero"><CruceCard cruce={llaves.tercero} /></div>}
          {conSemis && <div className="llaves-linea llaves-linea-der" aria-hidden="true" />}
          {conSemis && <div className="llaves-semi llaves-der"><CruceCard cruce={derecha} /></div>}
          <img className="llaves-copa" src="/brand/trofeo.webp" alt="" width={360} height={633} />
        </div>
      </div>
      {llaves.sueltos.length > 0 && (
        <section className="grupo llaves-sueltos">
          <h2>Otros cruces de semifinal</h2>
          <div className="partidos">{llaves.sueltos.map((p) => <PartidoCard key={p.id} partido={p} />)}</div>
        </section>
      )}
    </>
  )
}
