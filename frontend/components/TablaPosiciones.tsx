import type { Deporte, Fila, FilaFutbol, FilaVoley } from '@/lib/api'
import { rutaPais } from '@/lib/rutas'
import Link from 'next/link'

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

// `destacar`: id del equipo cuya fila se resalta (en la tabla del grupo de un equipo).
export function TablaPosiciones({ filas, deporte, destacar }: { filas: FilaTabla[]; deporte: Deporte; destacar?: number }) {
  const columnas = COLUMNAS[deporte]
  return (
    <>
      <div className="tabla-scroll">
        <table>
          <thead>
            <tr>
              <th>POS</th>
              <th className="izq">PAÍS</th>
              {columnas.map(([k, t]) => <th key={k} className={clase(k)}>{t}</th>)}
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.equipo.id} className={f.equipo.id === destacar ? 'propia' : undefined}>
                <td>{f.posicion}{f.empate_pendiente && '*'}</td>
                <td className="izq">
                  <div className="celda-equipo">
                    <Link href={rutaPais(f.equipo.pais.id)} className="celda-pais">
                      {f.equipo.pais.bandera_url && <img src={f.equipo.pais.bandera_url} alt="" />}
                      <span>{f.equipo.pais.nombre}</span>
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
