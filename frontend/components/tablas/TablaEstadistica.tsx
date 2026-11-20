import Link from 'next/link'
import type { FilaEstadistica } from '@/lib/api'
import type { TipoEstadistica } from '@/lib/competicion/estadisticas'
import { rutaPais } from '@/lib/comun/rutas'
import { Bandera } from '@/components/paises/Bandera'

// Una tabla de jugadores con el mismo estilo que las posiciones: puesto, jugador, país y el total en lima.
export function TablaEstadistica({ filas, tipo }: { filas: FilaEstadistica[]; tipo: TipoEstadistica }) {
  if (!filas.length) return <p className="vacio">{tipo.vacio}</p>
  return (
    <div className="tabla-scroll">
      <table>
        <thead>
          <tr>
            <th>POS</th>
            <th className="izq">JUGADOR</th>
            <th className="izq">PAÍS</th>
            <th className="pts">{tipo.columna}</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((f) => (
            <tr key={f.jugador.id}>
              <td>{f.posicion}</td>
              <td className="izq">
                <div className="celda-equipo">
                  <span>{f.jugador.nombre}{f.jugador.dorsal !== null && <small> · #{f.jugador.dorsal}</small>}</span>
                </div>
              </td>
              <td className="izq">
                <div className="celda-equipo">
                  <Link href={rutaPais(f.equipo.pais.id)} className="celda-pais">
                    <Bandera pais={f.equipo.pais} />
                    <span>{f.equipo.pais.nombre}</span>
                  </Link>
                  <small>· {f.equipo.ciclo.nombre}</small>
                </div>
              </td>
              <td className="pts">{f.total}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
