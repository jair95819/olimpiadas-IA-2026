import Link from 'next/link'
import type { Equipo, Partido } from '@/lib/api'
import type { Casilla, Cruce, Llaves as DatosLlaves } from '@/lib/competicion/llaves'
import { NombrePais } from '@/components/navegacion/Enlaces'
import { Estado, puntosDe } from './comun'
import { Bandera } from '@/components/paises/Bandera'

// La bandera en su ficha de esquinas desiguales; sin bandera, las tres primeras letras; sin equipo todavía, «?».
function Ficha({ equipo, tamano }: { equipo: Equipo | null; tamano?: 'grande' | 'campeon' }) {
  const clase = `ficha${tamano ? ` ${tamano}` : ''}${equipo ? '' : ' pendiente'}`
  if (!equipo) return <span className={clase}>?</span>
  return (
    <span className={clase}>
      {equipo.pais.bandera ? <Bandera pais={equipo.pais} /> : equipo.pais.nombre.slice(0, 3)}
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

// Formato del cartel de llaves del Mundial 26: tablero oscuro con el nombre de la competición, las semifinales en los extremos, el campeón y la final
// al centro y la copa abajo, saliendo del borde. Se ve desde 760px; por debajo, las llaves de una fase a la vez (`CrucesMovil`).
// Un partido único (sin semifinales) es solo el centro: campeón, final y copa.
// `titulo` es el nombre de la competición; con `href` lleva a la página de ese deporte. `hrefGrupos` pone el botón «Ver grupos»
// (solo si el deporte tiene fase de grupos).
export function Cartel({ llaves, titulo, href, hrefGrupos }: { llaves: DatosLlaves; titulo?: string; href?: string; hrefGrupos?: string | null }) {
  const [izquierda, derecha] = llaves.semifinales
  const conSemis = !!izquierda && !!derecha
  return (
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
  )
}
