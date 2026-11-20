import type { TipoIncidencia } from '@/lib/api'
import { INCIDENCIA } from '@/lib/comun/formato'
import { IconoDeporte } from './IconoDeporte'

// El ícono de una incidencia: balón para los goles (rojo si es autogol), tarjetas, el arco para el penal, un círculo tachado
// para las anulaciones, cronómetro para el tiempo muerto y flechas para los cambios. Con `papel`, un cambio se dibuja desde un jugador: flecha verde si entra, roja si sale.
// El color sale de los tokens vía `.incidencia-<tipo>` en los estilos (app/estilos/).
export function IconoIncidencia({ tipo, papel, tamano = 16 }: { tipo: TipoIncidencia; papel?: 'sale' | 'entra'; tamano?: number }) {
  const titulo = papel === 'entra' ? 'Entra' : papel === 'sale' ? 'Sale' : INCIDENCIA[tipo]
  return (
    <span className={`incidencia incidencia-${papel ?? tipo.toLowerCase()}`} role="img" aria-label={titulo} title={titulo}>
      {dibujo(tipo, papel, tamano)}
    </span>
  )
}

function dibujo(tipo: TipoIncidencia, papel: 'sale' | 'entra' | undefined, tamano: number) {
  const base = { viewBox: '0 0 24 24', width: tamano, height: tamano, 'aria-hidden': true }
  const trazo = { fill: 'none', stroke: 'currentColor', strokeWidth: 2.4, strokeLinecap: 'round', strokeLinejoin: 'round' } as const
  switch (tipo) {
    case 'AMARILLA':
    case 'ROJA':
      return <svg {...base}><rect x="6" y="2.5" width="12" height="19" rx="2.2" fill="currentColor" /></svg>
    case 'EXPULSION': // amarilla y roja juntas, una sobre otra
      return (
        <svg {...base}>
          <rect className="carta-amarilla" x="4" y="2.5" width="11" height="17" rx="2" />
          <rect className="carta-roja" x="9" y="5" width="11" height="17" rx="2" />
        </svg>
      )
    case 'DESCALIFICACION': // amarilla y roja por separado
      return (
        <svg {...base}>
          <rect className="carta-amarilla" x="2.5" y="4" width="8.5" height="16" rx="1.8" />
          <rect className="carta-roja" x="13" y="4" width="8.5" height="16" rx="1.8" />
        </svg>
      )
    case 'PENAL_SANCIONADO': // el arco y el punto de penal
      return (
        <svg {...base} {...trazo} strokeWidth={2.2}>
          <path d="M3 15V6.5h18V15" />
          <circle cx="12" cy="19" r="2" fill="currentColor" stroke="none" />
        </svg>
      )
    case 'ANULACION': // círculo tachado
      return (
        <svg {...base} {...trazo}>
          <circle cx="12" cy="12" r="8.5" />
          <path d="M6 6l12 12" />
        </svg>
      )
    case 'TIEMPO':
      return (
        <svg {...base} {...trazo}>
          <circle cx="12" cy="14" r="7.5" strokeWidth={2} />
          <path d="M12 10.5V14l2.5 1.5M9.5 2.5h5" />
        </svg>
      )
    case 'CAMBIO':
      return (
        <svg {...base} {...trazo}>
          {papel === 'entra' && <path d="M12 19V5M5.5 11.5 12 5l6.5 6.5" />}
          {papel === 'sale' && <path d="M12 5v14M5.5 12.5 12 19l6.5-6.5" />}
          {!papel && <path d="M7.5 19V5M2.5 10l5-5 5 5M16.5 5v14M11.5 14l5 5 5-5" />}
        </svg>
      )
    default:
      return <IconoDeporte deporte="futbol" tamano={tamano} />
  }
}
