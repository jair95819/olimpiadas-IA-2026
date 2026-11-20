import Link from 'next/link'
import { notFound } from 'next/navigation'
import type { ReactNode } from 'react'
import { AutoRefresh } from '@/components/comunes/AutoRefresh'
import { DetallePartido, PartidoPorJugar } from '@/components/partido/DetallePartido'
import { NombreDeporte, NombreEquipo } from '@/components/navegacion/Enlaces'
import { Forma } from '@/components/partido/Forma'
import { IconoDeporte } from '@/components/iconos/IconoDeporte'
import { IconoReloj } from '@/components/iconos/IconoReloj'
import { IconoSede } from '@/components/iconos/IconoSede'
import { Lado } from '@/components/partido/Lado'
import { Marcador } from '@/components/partido/Marcador'
import { RelojPartido } from '@/components/partido/RelojPartido'
import { api, type DetalleFutbol, type DetalleVoley, type Partido, type PartidoDetalle } from '@/lib/api'
import { DEPORTE, GENERO, fechaHora } from '@/lib/comun/formato'
import { rutaFase } from '@/lib/comun/rutas'
import { rachaDe } from '@/lib/partido/forma'
import { esFinal } from '@/lib/competicion/llaves'
import { esWalkover } from '@/lib/partido/marcador'
import { relojDe, relojEnVivo } from '@/lib/partido/reloj'
import { tablaDeSets } from '@/lib/partido/sets'
import { Bandera } from '@/components/paises/Bandera'

export default async function PartidoPagina({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params
  const p = await api.partido(id)
  if (!p) notFound()

  const { fase_grupo: fase } = p
  // Cómo llega cada equipo: sus últimos 3 partidos terminados antes de este.
  const categoria = await api.partidos({ disciplina: fase.disciplina, genero: fase.genero })
  const forma = (equipo: Partido['equipo_a']) => (equipo ? <Forma racha={rachaDe(equipo.id, categoria, { antesDe: p.fecha_hora })} /> : undefined)
  const nombre = (lado: 'A' | 'B') => <NombreEquipo equipo={lado === 'A' ? p.equipo_a : p.equipo_b} />
  // El reloj de un partido de fútbol en vivo; con la hora del servidor, para que corra bien aunque el equipo tenga la hora mal.
  const reloj = relojEnVivo(p)
  const ahora = Date.now()

  return (
    <>
      <div className="partido-etiquetas">
        <NombreDeporte disciplina={fase.disciplina} genero={fase.genero} className="chip chip-deporte">
          <IconoDeporte deporte={fase.deporte} tamano={18} />
          {DEPORTE[fase.deporte]} {GENERO[fase.genero].toLowerCase()}
        </NombreDeporte>
        <Link href={rutaFase(fase)} className={`chip chip-fase${esFinal(fase) ? ' chip-final' : ''}`}>{fase.nombre}</Link>
        <span className="chip chip-fecha"><IconoReloj tamano={16} />{fechaHora(p.fecha_hora)}</span>
        {p.estado === 'en_vivo' && <span className="estado vivo">En vivo</span>}
        {p.estado === 'finalizado' && <span className="chip chip-fin">Finalizado</span>}
      </div>

      <div className={`panel${esFinal(fase) ? ' panel-final' : ''}`}>
        <p className={`partido-sede${p.sede ? '' : ' sin-sede'}`}>
          <IconoSede tamano={18} />
          {p.sede || 'Sede por definir'}
        </p>
        {reloj && <RelojPartido reloj={reloj} ahora={ahora} />}
        <div className="partido-equipos">
          <Lado equipo={p.equipo_a} gana={!!p.equipo_a && p.ganador === p.equipo_a.id} forma={forma(p.equipo_a)} enlace />
          <Marcador partido={p} />
          <Lado equipo={p.equipo_b} derecha gana={!!p.equipo_b && p.ganador === p.equipo_b.id} forma={forma(p.equipo_b)} enlace />
        </div>
      </div>

      <Resultado partido={p} nombre={nombre} />
      {p.estado === 'en_vivo' && <AutoRefresh segundos={10} />}
    </>
  )
}

function Resultado({ partido: p, nombre }: { partido: PartidoDetalle; nombre: (lado: 'A' | 'B') => ReactNode }) {
  const d = p.detalle

  if (esWalkover(d)) {
    return (
      <div className="aviso">
        <strong>Walkover: gana {nombre(d.walkover)}.</strong>
        {d.notas_arbitro && <p>{d.notas_arbitro}</p>}
      </div>
    )
  }

  if (p.estado === 'programado') return <PartidoPorJugar partido={p} />

  switch (p.fase_grupo.deporte) {
    case 'futbol': {
      const f = d as DetalleFutbol
      const penales = p.estado === 'finalizado' && p.ganador && f.goles_a === f.goles_b
      return (
        <>
          {penales && <div className="aviso"><strong>Definido por penales: gana {p.ganador === p.equipo_a?.id ? nombre('A') : nombre('B')}.</strong></div>}
          <DetallePartido partido={p} incidencias={f.incidencias} reloj={relojDe(p)} />
        </>
      )
    }
    case 'voley': {
      const v = d as DetalleVoley
      return (
        <>
          <PuntosPorSet partido={p} detalle={v} nombre={nombre} />
          <DetallePartido partido={p} incidencias={v.incidencias} />
        </>
      )
    }
  }
}

// Puntos por set: encabezado (Equipo, 1er, 2do y 3er set) y una fila por equipo con su bandera; cada set es una casilla.
const NOMBRE_DEL_SET = ['1er', '2do', '3er']

function PuntosPorSet({ partido: p, detalle, nombre }: { partido: PartidoDetalle; detalle: DetalleVoley; nombre: (lado: 'A' | 'B') => ReactNode }) {
  const sets = tablaDeSets(detalle, p.estado)
  const fila = (lado: 'A' | 'B') => {
    const equipo = lado === 'A' ? p.equipo_a : p.equipo_b
    return (
      <tr>
        <th scope="row">
          {equipo?.pais.bandera && <Bandera pais={equipo.pais} />}
          {nombre(lado)}
        </th>
        {sets.map((f) => {
          const puntos = lado === 'A' ? f.a : f.b
          const clases = [f.ganador === lado ? 'gana' : '', f.actual ? 'actual' : '', puntos === null ? 'vacio' : ''].filter(Boolean).join(' ')
          return <td key={f.set} className={clases || undefined}><span>{puntos ?? '–'}</span></td>
        })}
      </tr>
    )
  }
  return (
    <>
      <h2>Puntos por set</h2>
      <table className="tabla-sets">
        <thead>
          <tr>
            <th scope="col">Equipo</th>
            {sets.map((f) => <th key={f.set} scope="col" className={f.actual ? 'actual' : undefined}>{NOMBRE_DEL_SET[f.set - 1]} set</th>)}
          </tr>
        </thead>
        <tbody>
          {fila('A')}
          {fila('B')}
        </tbody>
      </table>
    </>
  )
}
