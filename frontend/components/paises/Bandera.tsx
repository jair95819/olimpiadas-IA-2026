import type { Pais } from '@/lib/api'

// La bandera de un país: un archivo propio de /banderas (los prepara `assets/scripts/preparar-banderas.cjs`). Sin bandera no dibuja nada:
// quien la usa decide qué mostrar en su lugar (las tres primeras letras, un «?»…). Carga diferida: las filas que no se ven no la piden.
export function Bandera({ pais, className }: { pais: Pais; className?: string }) {
  if (!pais.bandera) return null
  return <img className={className} src={`/${pais.bandera}`} alt="" loading="lazy" decoding="async" />
}
