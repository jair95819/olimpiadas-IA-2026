/*
  La pantalla de Validación (`form[data-escaner]`): un lector de códigos de barras escribe el DNI o el código y pulsa Enter; cada lectura se envía en
  cola, se actualizan solo las zonas `data-region` (el campo no se toca, así sigue enfocado y listo para el siguiente jugador) y suena un pitido corto si
  se validó o grave si se rechazó.

  La cámara (`[data-camara]`): lee los códigos de barras con la cámara del equipo (librería html5-qrcode, incluida en `vendor/` y cargada solo al
  usarla) y manda cada lectura por el mismo camino que el lector de teclado. Necesita una conexión segura (https o localhost): los navegadores no dejan
  abrir la cámara desde una dirección http de la red local.
*/

import { avisar } from './avisos.js'

let camaraActiva = false
// En un celular enfocar el campo abre el teclado en pantalla: allí se usa la cámara y el campo queda para escribir a mano.
const tactil = () => window.matchMedia?.('(pointer: coarse)').matches

/** En la pantalla de Validación el cursor vuelve al campo del lector (en el celular o con la cámara abierta, no). */
export function enfocarLector() {
  if (camaraActiva || tactil()) return
  document.querySelector('[data-escaner-input]')?.focus()
}

/** Cambia solo las zonas marcadas con `data-region` por las de la respuesta. */
export function reemplazarRegiones(doc) {
  document.querySelectorAll('[data-region]').forEach((zona) => {
    const nueva = doc.querySelector(`[data-region="${zona.dataset.region}"]`)
    if (nueva) zona.replaceWith(nueva)
  })
}

let audio = null
/** Pitido agudo si se validó, dos graves si se rechazó (y vibración en el celular). */
function sonar(bien) {
  try {
    audio = audio || new (window.AudioContext || window.webkitAudioContext)()
    const ahora = audio.currentTime
    const tono = (frecuencia, inicio, duracion) => {
      const oscilador = audio.createOscillator()
      const volumen = audio.createGain()
      oscilador.frequency.value = frecuencia
      volumen.gain.value = 0.15
      oscilador.connect(volumen)
      volumen.connect(audio.destination)
      oscilador.start(ahora + inicio)
      oscilador.stop(ahora + inicio + duracion)
    }
    if (bien) tono(1100, 0, 0.12)
    else {
      tono(220, 0, 0.18)
      tono(180, 0.24, 0.26)
    }
  } catch {
    /* sin audio: solo se ve el resultado */
  }
  navigator.vibrate?.(bien ? 60 : [120, 60, 120])
}

// Lecturas pendientes: si el lector manda dos códigos seguidos, se atienden en orden y ninguno se pierde.
const cola = []
let procesando = false
export function encolar(codigo) {
  const form = document.querySelector('form[data-escaner]')
  if (!form || !codigo) return
  cola.push({ form, codigo })
  atenderLecturas()
}
async function atenderLecturas() {
  if (procesando) return
  procesando = true
  while (cola.length) {
    const { form, codigo } = cola.shift()
    const datos = new FormData(form)
    datos.set('codigo', codigo)
    try {
      const r = await fetch(form.action, {
        method: 'POST', body: datos, credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' },
      })
      if (new URL(r.url).pathname.startsWith('/panel/entrar')) return void (location.href = r.url)
      if (!r.ok) throw new Error(`código ${r.status}`)
      reemplazarRegiones(new DOMParser().parseFromString(await r.text(), 'text/html'))
      sonar(document.querySelector('[data-resultado]')?.dataset.resultado === 'success')
    } catch (err) {
      avisar(`No se pudo validar «${codigo}» (${err.message}). Revisa la conexión y vuelve a escanearlo.`)
      sonar(false)
    }
  }
  procesando = false
  enfocarLector()
}


// --- Cámara ---------------------------------------------------------------

const FORMATOS = ['CODE_39', 'CODE_128', 'CODE_93', 'ITF', 'EAN_13', 'EAN_8', 'QR_CODE']
let lector = null
let libreria = null
let ultimaLectura = { codigo: '', cuando: 0 }

function cargarLibreria(url) {
  if (window.Html5Qrcode) return Promise.resolve()
  libreria ||= new Promise((resuelve, falla) => {
    const script = document.createElement('script')
    script.src = url
    script.onload = resuelve
    script.onerror = () => {
      libreria = null
      falla(new Error('no se pudo cargar el lector de la cámara'))
    }
    document.head.append(script)
  })
  return libreria
}

function textoDeError(err) {
  const nombre = err?.name || ''
  if (nombre === 'NotAllowedError' || /permission/i.test(String(err))) return 'No diste permiso para usar la cámara. Actívalo en el navegador y vuelve a intentarlo.'
  if (nombre === 'NotFoundError' || /no cameras|requested device not found/i.test(String(err))) return 'No se encontró ninguna cámara en este equipo.'
  if (nombre === 'NotReadableError') return 'La cámara está en uso por otra aplicación.'
  return `No se pudo abrir la cámara (${err?.message || err}).`
}

/** Una lectura de la cámara: se manda como si la hubiera escrito el lector. La cámara repite la lectura varias veces por segundo
 * mientras el código está a la vista: el mismo código no se vuelve a mandar hasta que sale de cuadro un momento. */
function alDecodificar(texto) {
  const ahora = Date.now()
  const codigo = String(texto).trim()
  if (!codigo) return
  const sigueALaVista = codigo === ultimaLectura.codigo && ahora - ultimaLectura.cuando < 2500
  ultimaLectura = { codigo, cuando: ahora } // se renueva con cada lectura
  if (!sigueALaVista) encolar(codigo)
}

async function encenderCamara(boton) {
  const panel = document.querySelector('[data-camara-panel]')
  const estado = panel.querySelector('[data-camara-estado]')
  panel.hidden = false
  if (!window.isSecureContext) {
    estado.textContent = 'La cámara solo se puede usar desde una conexión segura (https) o desde este mismo equipo (localhost). Abre el panel con https:// o usa un lector de código de barras.'
    return
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    estado.textContent = 'Este navegador no permite usar la cámara.'
    return
  }
  estado.textContent = 'Abriendo la cámara…'
  boton.disabled = true
  try {
    await cargarLibreria(boton.dataset.libreria)
    lector ||= new window.Html5Qrcode('camara-video', {
      formatsToSupport: FORMATOS.map((f) => window.Html5QrcodeSupportedFormats[f]),
      useBarCodeDetectorIfSupported: true, // el detector del propio navegador, cuando lo trae, lee mucho mejor
      verbose: false,
    })
    // Los códigos de barras son anchos y bajos: el recuadro de lectura también.
    const configuracion = {
      fps: 10,
      qrbox: (ancho) => ({ width: Math.floor(ancho * 0.9), height: Math.floor(Math.max(90, ancho * 0.3)) }),
    }
    try {
      await lector.start({ facingMode: 'environment' }, configuracion, alDecodificar, () => {})
    } catch (err) {
      // Sin cámara trasera (una laptop, por ejemplo): se usa la que haya.
      if (err?.name === 'NotAllowedError') throw err
      const camaras = await window.Html5Qrcode.getCameras()
      if (!camaras.length) throw err
      await lector.start(camaras[camaras.length - 1].id, configuracion, alDecodificar, () => {})
    }
    camaraActiva = true
    estado.textContent = 'Cámara lista: acerca el código de barras. Cada lectura valida a un jugador y la cámara sigue encendida para el siguiente.'
    boton.hidden = true
    panel.querySelector('[data-camara-detener]').hidden = false
    document.activeElement?.blur?.()
    panel.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  } catch (err) {
    estado.textContent = textoDeError(err)
  } finally {
    boton.disabled = false
  }
}

async function apagarCamara() {
  const panel = document.querySelector('[data-camara-panel]')
  try {
    await lector?.stop()
  } catch {
    /* ya estaba apagada */
  }
  camaraActiva = false
  if (panel) {
    panel.hidden = true
    panel.querySelector('[data-camara-detener]').hidden = true
  }
  const boton = document.querySelector('[data-camara]')
  if (boton) boton.hidden = false
  enfocarLector()
}

/** Conecta el lector: el cursor vuelve al campo si se hace clic fuera, y los botones de la cámara. */
export function iniciarLector() {
  // Si se hace clic fuera, el cursor vuelve al lector (salvo que el clic caiga en un botón o enlace).
  document.addEventListener('focusout', (e) => {
    if (e.target.matches?.('[data-escaner-input]') && !e.relatedTarget) setTimeout(() => e.target.focus(), 30)
  })

  document.addEventListener('click', (e) => {
    const encender = e.target.closest('[data-camara]')
    if (encender) return void encenderCamara(encender)
    if (e.target.closest('[data-camara-detener]')) apagarCamara()
  })
  window.addEventListener('pagehide', () => {
    if (camaraActiva) lector?.stop().catch(() => {})
  })
}
