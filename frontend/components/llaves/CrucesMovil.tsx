import Link from 'next/link'
import type { Equipo, Partido } from '@/lib/api'
import type { Casilla, Cruce, Llaves as DatosLlaves } from '@/lib/competicion/llaves'
import { Estado, puntosDe } from './comun'
import type { FaseDeLlaves } from './LlavesPorFase'
import { Bandera } from '@/components/paises/Bandera'

// --- El celular: una fase a la vez, con los colores del evento (la final, dorada) ---------------------------------

// Un lado del cruce: bandera, abreviatura (o el nombre, si no la tienen) y los puntos; si todavía no se sabe quién, de dónde sale («1.º Grupo A»).
function LadoMovil({ casilla, partido }: { casilla: Casilla; partido: Partido | null }) {
  const { equipo, etiqueta } = casilla
  const puntos = equipo ? puntosDe(partido, equipo.id) : null
  const gana = !!equipo && !!partido?.ganador && partido.ganador === equipo.id
  const pierde = !!equipo && partido?.estado === 'finalizado' && !!partido.ganador && partido.ganador !== equipo.id
  if (!equipo) {
    return <div className="llave-eq espera"><span className="llave-sin-bandera" aria-hidden="true">?</span><span className="llave-espera">{etiqueta}</span></div>
  }
  return (
    <div className={`llave-eq${gana ? ' gana' : ''}${pierde ? ' perdio' : ''}`}>
      {equipo.pais.bandera ? <Bandera pais={equipo.pais} /> : <span className="llave-sin-bandera" aria-hidden="true" />}
      <abbr className="codigo" title={equipo.pais.nombre}>{equipo.pais.abreviatura || equipo.pais.nombre}</abbr>
      {puntos !== null && <b className="tanteo">{puntos}</b>}
    </div>
  )
}

// `conTitulo`: las semifinales dicen cuál es («Semifinal 1»); la final y el tercer puesto ya lo dicen en el título de arriba.
function CruceMovil({ cruce, conTitulo, final, campeon }: { cruce: Cruce; conTitulo?: boolean; final?: boolean; campeon?: Equipo | null }) {
  const clase = `llave-cruce${final ? ' es-final' : ''}`
  const contenido = (
    <>
      <div className="llave-estado">{conTitulo ? <strong>{cruce.titulo}</strong> : <span />}<Estado cruce={cruce} /></div>
      <div className="llave-equipos">
        <LadoMovil casilla={cruce.a} partido={cruce.partido} />
        <LadoMovil casilla={cruce.b} partido={cruce.partido} />
      </div>
      {final && campeon && <div className="llave-campeon">Campeón · {campeon.pais.nombre}</div>}
    </>
  )
  return cruce.partido
    ? <Link href={`/partido/${cruce.partido.id}`} className={clase}>{contenido}</Link>
    : <div className={clase}>{contenido}</div>
}

// Las fases que se ofrecen en el celular: Semifinal (si hay) y Final, con el tercer puesto debajo.
export function fasesDelCelular(llaves: DatosLlaves): FaseDeLlaves[] {
  const fases: FaseDeLlaves[] = []
  if (llaves.semifinales.length) {
    fases.push({ clave: 'semifinal', nombre: 'Semifinal', bloques: [{ cruces: llaves.semifinales.map((c) => <CruceMovil key={c.id} cruce={c} conTitulo />) }] })
  }
  fases.push({
    clave: 'final',
    nombre: 'Final',
    bloques: [
      { titulo: 'Final', final: true, cruces: [<CruceMovil key={llaves.final.id} cruce={llaves.final} final campeon={llaves.campeon} />] },
      ...(llaves.tercero ? [{ titulo: 'Tercer puesto', cruces: [<CruceMovil key={llaves.tercero.id} cruce={llaves.tercero} />] }] : []),
    ],
  })
  return fases
}
