// Criterios del reinado y su peso en la nota final (%), según la lámina «¿Qué hemos preparado?». Suman 100.
// Candidatas, puntajes y votos todavía no existen en el sistema: se agregan cuando Jair confirme cómo se manejan.
export const CRITERIOS_REINADO = [
  { nombre: 'Preguntas', peso: 25 },
  { nombre: 'Talento', peso: 25 },
  { nombre: 'Ecotraje típico', peso: 25 },
  { nombre: 'Pasarela y desenvolvimiento', peso: 10 },
  { nombre: 'Votos', peso: 15 },
] as const
