import type { Racha, Resultado } from '@/lib/partido/forma'

const TEXTO: Record<Resultado, string> = { G: 'Ganó', E: 'Empató', P: 'Perdió' }

// Rendimiento en los últimos partidos con una bolita por partido: verde si ganó, amarilla si empató, roja si perdió,
// del más antiguo (izquierda) al más reciente (derecha).
export function Forma({ racha }: { racha: Racha[] }) {
  if (!racha.length) return <span className="forma forma-vacia">Sin partidos jugados</span>
  const resumen = racha.map((r) => `${TEXTO[r.resultado]}${r.rival ? ` vs ${r.rival.pais.nombre}` : ''}`)
  return (
    <span className="forma" role="img" aria-label={`Últimos partidos, del más antiguo al más reciente: ${resumen.join(', ')}`}>
      {racha.map((r, n) => (
        <i key={r.partido.id} className={`bolita ${r.resultado.toLowerCase()}`} title={resumen[n]} />
      ))}
    </span>
  )
}
