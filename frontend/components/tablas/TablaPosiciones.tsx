import type { Deporte, Fila, FilaFutbol, FilaVoley } from '@/lib/api'
import { rutaPais } from '@/lib/comun/rutas'
import Link from 'next/link'
import { Bandera } from '@/components/paises/Bandera'

type Columnas = [clave: string, titulo: string][]

// Puntos primero, como en el diseño de las tablas.
const COLUMNAS: Record<'futbol' | 'voley', Columnas> = {
  futbol: [['pts', 'PTS'], ['pj', 'PJ'], ['g', 'PG'], ['e', 'PE'], ['p', 'PP'], ['gf', 'GF'], ['gc', 'GC'], ['dg', 'DF']],
  voley: [
    ['pts', 'PTS'], ['pj', 'PJ'], ['g', 'PG'], ['p', 'PP'], ['sf', 'SF'], ['sc', 'SC'], ['ds', 'DS'],
    ['pf', 'PF'], ['pc', 'PC'], ['dp', 'DP'],
  ],
}

// En celular no caben todas: estas se ocultan (la diferencia ya resume goles y sets).
const OPCIONALES = new Set(['gf', 'gc', 'sf', 'sc', 'pf', 'pc'])
const clase = (k: string) => [k === 'pts' && 'pts', OPCIONALES.has(k) && 'opc'].filter(Boolean).join(' ') || undefined

type FilaTabla = Fila<FilaFutbol> | Fila<FilaVoley>

const valor = (f: FilaTabla, clave: string) => (f as unknown as Record<string, number>)[clave]

// `destacar`: id del equipo cuya fila se resalta (en la tabla del grupo de un equipo). `clasifican`: cuántos de la tabla pasan a la eliminatoria
// (`lib/competicion/clasifican.ts`): en el celular llevan una franja verde a la izquierda y los demás, gris.
export function TablaPosiciones({ filas, deporte, destacar, clasifican = 0 }: {
  filas: FilaTabla[]
  deporte: Deporte
  destacar?: number
  clasifican?: number
}) {
  const columnas = COLUMNAS[deporte]
  return (
    <>
      <div className="tabla-scroll">
        <table className="tabla-posiciones">
          <thead>
            <tr>
              <th>POS</th>
              <th className="izq">PAÍS</th>
              {columnas.map(([k, t]) => <th key={k} className={clase(k)}>{t}</th>)}
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.equipo.id} className={[f.equipo.id === destacar && 'propia', f.posicion <= clasifican && 'clasifica'].filter(Boolean).join(' ') || undefined}>
                <td>{f.posicion}{f.empate_pendiente && '*'}</td>
                <td className="izq">
                  <div className={`celda-equipo${f.equipo.pais.abreviatura ? ' con-abrev' : ''}`}>
                    <Link href={rutaPais(f.equipo.pais.id)} className="celda-pais">
                      <Bandera pais={f.equipo.pais} />
                      <span className="nombre-pais">{f.equipo.pais.nombre}</span>
                      {f.equipo.pais.abreviatura && <abbr className="abrev" title={f.equipo.pais.nombre}>{f.equipo.pais.abreviatura}</abbr>}
                    </Link>
                    <small>· {f.equipo.ciclo.nombre}</small>
                  </div>
                </td>
                {columnas.map(([k]) => <td key={k} className={clase(k)}>{valor(f, k)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {filas.some((f) => f.empate_pendiente) && (
        <p className="nota">* Empate sin resolver: lo define la organización.</p>
      )}
    </>
  )
}
