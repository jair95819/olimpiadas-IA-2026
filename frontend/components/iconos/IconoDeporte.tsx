import type { Deporte } from '@/lib/api'

// El distintivo de cada deporte: balón de fútbol y balón de vóley. Es el mismo en las tarjetas de partido y en Deportes.
export function IconoDeporte({ deporte, tamano = 16 }: { deporte: Deporte; tamano?: number }) {
  const base = { viewBox: '0 0 24 24', width: tamano, height: tamano, fill: 'none', stroke: 'currentColor', strokeWidth: 1.8, 'aria-hidden': true }
  if (deporte === 'futbol') {
    return (
      <svg {...base}>
        <circle cx="12" cy="12" r="10" />
        <path d="M12 7.2 16.6 10.5 14.8 15.9H9.2L7.4 10.5Z" fill="currentColor" />
        <path d="M12 7.2V2.2M16.6 10.5l4.8-1.6M14.8 15.9 17.8 20M9.2 15.9 6.2 20M7.4 10.5 2.6 8.9" />
      </svg>
    )
  }
  return (
    <svg {...base}>
      <circle cx="12" cy="12" r="10" />
      {[0, 120, 240].map((giro) => (
        <path key={giro} d="M12 12C13.5 8 12 5 8.5 3.2" transform={`rotate(${giro} 12 12)`} />
      ))}
    </svg>
  )
}
