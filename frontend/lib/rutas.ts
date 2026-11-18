// Las páginas a las que llevan los nombres de países, deportes y fases, en un solo lugar.

import type { Fase } from './api'

/** La página de un país: su plantel, resultados y tablas. */
export const rutaPais = (id: number) => `/paises/${id}`

/** La página de un deporte (una categoría: «Fútbol masculino»), que abre en sus partidos. */
export const rutaCategoria = (disciplina: number | string, genero: string) => `/categoria/${disciplina}/${genero}/partidos`

/** La página de una fase dentro de su deporte: la tabla de los grupos, o las llaves si es eliminatoria. */
export const rutaFase = (fase: Pick<Fase, 'disciplina' | 'genero' | 'tipo'>) =>
  `/categoria/${fase.disciplina}/${fase.genero}/${fase.tipo === 'grupo' ? 'grupos' : 'eliminatoria'}`

