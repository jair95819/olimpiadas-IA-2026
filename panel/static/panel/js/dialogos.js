/*
  Las ventanas (<dialog>) de la gestión de un partido:
  - Los botones de incidencia abren una ventana con los campos que pide ese tipo. Quien sale en un Cambio y quien anota o asiste (gol, gol de penal,
    autogol) solo se elige entre los que están en la cancha (`data-cancha`); «Entra» viene ya filtrado a la banca. Las tarjetas se ofrecen a todos los
    convocados.
  - La × de una incidencia de fútbol (`[data-anular]`) abre el cuadro de anular, con las razones que corresponden a lo que se anula.
*/

const SOLO_EN_CANCHA = ['GOL', 'PENAL', 'AUTOGOL', 'CAMBIO']
const ETIQUETA_JUGADOR = {
  GOL: 'Goleador', PENAL: 'Goleador', AUTOGOL: 'Jugador que anotó en contra', CAMBIO: 'Sale',
}

function abrirIncidencia(boton) {
  const dialogo = document.getElementById(`dlg-${boton.dataset.dialogo}`)
  if (!dialogo) return
  const tipo = boton.dataset.tipo
  dialogo.querySelector('form').reset()
  // En un cambio (el que sale), un gol, un gol de penal y un autogol solo cuentan los que están en la cancha, igual que
  // para la asistencia; en lo demás (tarjetas) se ofrecen todos los convocados: un suplente solo puede ser amonestado.
  const filtrar = (select, soloEnCancha) => {
    select.todas ||= [...select.options]
    select.replaceChildren(...select.todas.filter((o) => !soloEnCancha || !o.value || o.dataset.cancha === '1'))
    select.value = ''
  }
  const quien = dialogo.querySelector('select[name=jugador]')
  filtrar(quien, SOLO_EN_CANCHA.includes(tipo))
  const pase = dialogo.querySelector('select[name=asistencia]')
  if (pase) filtrar(pase, true)
  dialogo.querySelector('[name=tipo]').value = tipo
  dialogo.querySelector('[data-titulo]').textContent = boton.dataset.titulo
  const etiqueta = dialogo.querySelector('[data-etiqueta-jugador]')
  if (etiqueta) etiqueta.textContent = ETIQUETA_JUGADOR[tipo] || 'Jugador'
  // Cada campo dice para qué tipos sirve: el resto se oculta y no se envía.
  dialogo.querySelectorAll('[data-solo]').forEach((campo) => {
    const visible = campo.dataset.solo.split(' ').includes(tipo)
    campo.hidden = !visible
    campo.querySelectorAll('select, input').forEach((c) => {
      c.disabled = !visible
      c.required = visible && (c.dataset.req || '').split(' ').includes(tipo)
    })
  })
  dialogo.showModal()
  dialogo.querySelector('input[name=minuto], select:not(:disabled)')?.focus()
}

/** El cuadro de anular una incidencia de fútbol: solo ofrece las razones que corresponden a lo que se anula. */
function abrirAnulacion(boton) {
  const dialogo = document.getElementById('dlg-anular')
  if (!dialogo) return
  dialogo.querySelector('[name=token]').value = boton.dataset.token
  dialogo.querySelector('[data-titulo]').textContent = boton.dataset.titulo
  const permitidas = (boton.dataset.razones || '').split(' ').filter(Boolean)
  const select = dialogo.querySelector('select[name=razon]')
  select.todas ||= [...select.options] // la primera es «Sin razón»
  select.replaceChildren(...select.todas.filter((o, n) => n === 0 || permitidas.includes(o.value)))
  select.value = ''
  select.disabled = !permitidas.length
  dialogo.querySelector('[data-razones-campo]').hidden = !permitidas.length
  dialogo.showModal()
}

export function iniciarDialogos() {
  document.addEventListener('click', (e) => {
    const incidencia = e.target.closest('[data-dialogo]')
    if (incidencia) return abrirIncidencia(incidencia)
    const anular = e.target.closest('[data-anular]')
    if (anular) return abrirAnulacion(anular)
    const abrir = e.target.closest('[data-abrir]')
    if (abrir) return document.getElementById(abrir.dataset.abrir)?.showModal()
    const cerrar = e.target.closest('[data-cerrar]')
    if (cerrar) return cerrar.closest('dialog').close()
    // Un clic en el fondo oscuro cierra la ventana
    if (e.target.matches('dialog.dialogo')) e.target.close()
  })
}
