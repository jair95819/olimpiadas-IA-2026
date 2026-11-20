/*
  Panel de la Mesa de Control: lo mínimo para operar un partido en vivo sin recargar la página.
  - Los botones de incidencia abren una ventana (<dialog>) con los campos que pide ese tipo.
  - Los formularios con `data-rapido` se envían por fetch y la página se actualiza con la respuesta (el servidor responde
    con la misma página ya cambiada, con su aviso de «guardado» o de error).
  - Las páginas con `data-refrescar="<segundos>"` se actualizan solas (la lista de partidos, los cambios por registrar).
  - La pantalla de Validación (`form[data-escaner]`): un lector de códigos de barras escribe el DNI o el código y pulsa Enter;
    cada lectura se envía en cola, se actualizan solo las zonas `data-region` (el campo no se toca, así sigue enfocado y listo
    para el siguiente jugador) y suena un pitido corto si se validó o grave si se rechazó.
  - La cámara (`[data-camara]`): lee los códigos de barras con la cámara del equipo (librería html5-qrcode, incluida en
    `vendor/` y cargada solo al usarla) y manda cada lectura por el mismo camino que el lector de teclado. Necesita una conexión
    segura (https o localhost): los navegadores no dejan abrir la cámara desde una dirección http de la red local.
  - Las filas `[data-desliza]` (pestañas de un partido, deporte de la Mesa) van siempre en una sola fila: si no caben se deslizan
    y una flecha tenue (`mas-izq` / `mas-der`) avisa que hay más opciones hacia ese lado. La opción elegida queda a la vista.
  - Las listas «Ver más» (`<details id>`) y el panel de filtros del celular de la Mesa (`input.filtros-chk`) siguen abiertos cuando la página se actualiza sola.
  - El formulario de inhabilitación de la Mesa (`[data-inhabilitar]`) filtra el equipo y el jugador según el país elegido; su × (`[data-cerrar-details]`) lo cierra.
  - Los `<details data-recordar="clave">` (equipos de la Alineación, fases de la Competición) recuerdan en la sesión si quedaron abiertos o plegados;
    uno con errores de formulario se abre siempre.
  - Los botones de fase de las llaves del celular (`[data-llave-fase]`) muestran solo los cruces de esa fase (`[data-llave-panel]`).
  - Los relojes de fútbol (`[data-reloj]`, con sus marcas y la hora del servidor) se mueven cada segundo: dos tiempos de 15
    minutos con segundos (07:32) y, pasado el tiempo sin que la Mesa lo finalice, tiempo adicional (15+00:30…). Es la misma regla de
    `torneo/reloj.py` y `frontend/lib/reloj.ts`.
  - Los avisos (`.aviso-flotante`) son pop-ups: los de éxito se cierran solos a los 5 segundos y los de error o advertencia
    esperan a que se cierren con la ×. Se pasan a un contenedor fuera del <main>, así la actualización automática no los quita.
  - En el cuadro de una incidencia, quien sale en un Cambio y quien anota o asiste (gol, gol de penal, autogol) solo se elige entre los que están
    en la cancha (`data-cancha`); «Entra» viene ya filtrado a la banca. Las tarjetas se ofrecen a todos los convocados.
  - La × de una incidencia de fútbol (`[data-anular]`) abre el cuadro de anular, con las razones que corresponden a lo que se anula.
  Sin este archivo los formularios siguen funcionando como envíos normales; solo las ventanas de incidencia y el lector lo necesitan.
*/
(() => {
  const SOLO_EN_CANCHA = ['GOL', 'PENAL', 'AUTOGOL', 'CAMBIO']
  const ETIQUETA_JUGADOR = {
    GOL: 'Goleador', PENAL: 'Goleador', AUTOGOL: 'Jugador que anotó en contra', CAMBIO: 'Sale',
  }

  /** Reemplaza el <main> por el de la respuesta (misma estructura, datos nuevos), sin cerrar las listas «Ver más» abiertas
   * ni mover las filas que se deslizan. */
  /** Los `<details data-recordar>` vuelven a como los dejó la persona en esta sesión del navegador (sessionStorage; si no hay, quedan como llegaron). */
  function iniciarRecordados() {
    document.querySelectorAll('details[data-recordar]').forEach((d) => {
      if (d.dataset.listo) return
      d.dataset.listo = '1'
      const clave = `panel:${d.dataset.recordar}`
      try {
        const guardado = sessionStorage.getItem(clave)
        if (guardado === '0') d.removeAttribute('open')
        else if (guardado === '1') d.setAttribute('open', '')
      } catch { /* sin almacenamiento: queda como llegó */ }
      if (d.querySelector('.errorlist, .con-error')) d.setAttribute('open', '') // lo que falló no se esconde
      d.addEventListener('toggle', () => {
        try { sessionStorage.setItem(clave, d.open ? '1' : '0') } catch { /* nada */ }
      })
    })
  }

  function reemplazarMain(html) {
    const doc = new DOMParser().parseFromString(html, 'text/html')
    const nuevo = doc.querySelector('main')
    if (!nuevo) throw new Error('respuesta sin contenido')
    const abiertas = [...document.querySelectorAll('details[id][open]')].map((d) => d.id)
    const filtros = [...document.querySelectorAll('input.filtros-chk:checked')].map((c) => c.id)
    const desplazadas = [...document.querySelectorAll('[data-desliza] > nav')].map((n) => n.scrollLeft)
    document.querySelector('main').replaceWith(nuevo)
    document.title = doc.title
    abiertas.forEach((id) => document.getElementById(id)?.setAttribute('open', ''))
    filtros.forEach((id) => { const c = document.getElementById(id); if (c) c.checked = true })
    iniciarDeslizables(desplazadas)
    iniciarRecordados()
    mostrarAvisos()
    enfocarLector()
  }

  // --- Avisos (pop-ups) ---------------------------------------------------------

  function contenedorDeAvisos() {
    let caja = document.getElementById('avisos')
    if (!caja) {
      caja = document.createElement('div')
      caja.id = 'avisos'
      caja.className = 'avisos'
      caja.setAttribute('role', 'status')
      document.body.append(caja)
    }
    return caja
  }

  /** Hace que un aviso se pueda cerrar con la × y, si trae `data-cierra` (ms), que se cierre solo. */
  function programarAviso(aviso) {
    if (aviso.dataset.listo) return
    aviso.dataset.listo = '1'
    const cerrar = () => {
      aviso.classList.add('sale')
      setTimeout(() => aviso.remove(), 250)
    }
    aviso.querySelector('.aviso-cerrar')?.addEventListener('click', cerrar)
    const ms = Number(aviso.dataset.cierra)
    if (ms) setTimeout(cerrar, ms)
  }

  /** Pasa los avisos que trae la página al contenedor fijo y los programa. */
  function mostrarAvisos() {
    document.querySelectorAll('main .avisos').forEach((trae) => {
      trae.querySelectorAll('.aviso-flotante').forEach((aviso) => {
        contenedorDeAvisos().append(aviso)
        programarAviso(aviso)
      })
      trae.remove()
    })
  }

  // --- Filas que se deslizan ---------------------------------------------------

  /** Marca cada fila `[data-desliza]` con `mas-izq` / `mas-der` según le quede por mostrar a cada lado, y conecta sus flechas.
   * `posiciones` (opcional) devuelve cada fila a donde estaba; si no, deja a la vista la opción elegida. */
  function iniciarDeslizables(posiciones = []) {
    document.querySelectorAll('[data-desliza]').forEach((caja, n) => {
      const fila = caja.querySelector('nav')
      if (!fila || caja.dataset.listo) return
      caja.dataset.listo = '1'
      const medir = () => {
        const sobra = fila.scrollWidth - fila.clientWidth
        caja.classList.toggle('mas-izq', fila.scrollLeft > 4)
        caja.classList.toggle('mas-der', fila.scrollLeft < sobra - 4)
      }
      const elegida = fila.querySelector('[aria-current]')
      if (posiciones[n] !== undefined) fila.scrollLeft = posiciones[n]
      else if (elegida) fila.scrollLeft = elegida.offsetLeft - (fila.clientWidth - elegida.offsetWidth) / 2
      fila.addEventListener('scroll', medir, { passive: true })
      new ResizeObserver(medir).observe(fila) // al girar el celular o cambiar el ancho (y al primer pintado)
      caja.querySelectorAll('[data-desliza-paso]').forEach((flecha) => {
        flecha.addEventListener('click', () => {
          fila.scrollBy({ left: Number(flecha.dataset.deslizaPaso) * fila.clientWidth * 0.7, behavior: 'smooth' })
        })
      })
      medir()
    })
  }

  let camaraActiva = false
  // En un celular enfocar el campo abre el teclado en pantalla: allí se usa la cámara y el campo queda para escribir a mano.
  const tactil = () => window.matchMedia?.('(pointer: coarse)').matches

  /** En la pantalla de Validación el cursor vuelve al campo del lector (en el celular o con la cámara abierta, no). */
  function enfocarLector() {
    if (camaraActiva || tactil()) return
    document.querySelector('[data-escaner-input]')?.focus()
  }

  /** Cambia solo las zonas marcadas con `data-region` por las de la respuesta. */
  function reemplazarRegiones(doc) {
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
  function encolar(codigo) {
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

  // Si se hace clic fuera, el cursor vuelve al lector (salvo que el clic caiga en un botón o enlace).
  document.addEventListener('focusout', (e) => {
    if (e.target.matches?.('[data-escaner-input]') && !e.relatedTarget) setTimeout(() => e.target.focus(), 30)
  })

  function avisar(texto) {
    const aviso = document.createElement('div')
    aviso.className = 'aviso-flotante error'
    const mensaje = document.createElement('span')
    mensaje.textContent = texto
    const cerrar = document.createElement('button')
    cerrar.type = 'button'
    cerrar.className = 'aviso-cerrar'
    cerrar.setAttribute('aria-label', 'Cerrar aviso')
    cerrar.textContent = '×'
    aviso.append(mensaje, cerrar)
    contenedorDeAvisos().append(aviso)
    programarAviso(aviso)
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

  document.addEventListener('submit', async (e) => {
    const lector = e.target.closest('form[data-escaner]')
    if (lector) {
      e.preventDefault()
      const campo = lector.querySelector('[data-escaner-input]')
      const codigo = campo.value.trim()
      campo.value = '' // vacío ya: el lector puede mandar el siguiente código sin esperar
      encolar(codigo)
      return
    }
    const form = e.target.closest('form[data-rapido]')
    if (!form) return
    e.preventDefault()
    const botones = [...form.querySelectorAll('button')]
    botones.forEach((b) => (b.disabled = true))
    try {
      const r = await fetch(form.action, {
        method: 'POST', body: new FormData(form, e.submitter), credentials: 'same-origin',
        headers: { 'X-Requested-With': 'fetch' },
      })
      if (new URL(r.url).pathname.startsWith('/panel/entrar')) return void (location.href = r.url) // la sesión venció
      if (!r.ok) throw new Error(`código ${r.status}`)
      const html = await r.text()
      // `data-regiones`: solo se cambian las zonas marcadas (en Validación la cámara no debe reiniciarse).
      if (form.hasAttribute('data-regiones')) reemplazarRegiones(new DOMParser().parseFromString(html, 'text/html'))
      else reemplazarMain(html)
    } catch (err) {
      botones.forEach((b) => (b.disabled = false))
      avisar(`No se pudo guardar (${err.message}). Revisa la conexión e inténtalo de nuevo.`)
    }
  })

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

  document.addEventListener('click', (e) => {
    const encender = e.target.closest('[data-camara]')
    if (encender) return void encenderCamara(encender)
    if (e.target.closest('[data-camara-detener]')) apagarCamara()
  })
  window.addEventListener('pagehide', () => {
    if (camaraActiva) lector?.stop().catch(() => {})
  })

  // --- Relojes de fútbol -------------------------------------------------------

  const MINUTOS_POR_TIEMPO = 15

  /** El texto del reloj en `ahora` (ms): «07:32», «15+00:30» (tiempo adicional) o «Entretiempo». Misma regla que `torneo/reloj.py`. */
  function textoDelReloj(r, ahora) {
    const hora = (t) => (t ? Date.parse(t) : null)
    if (!r.inicio_1t) return ''
    if (!r.inicio_2t && r.fin_1t && !r.fin) return 'Entretiempo'
    const segundo = !!r.inicio_2t
    const desde = hora(segundo ? r.inicio_2t : r.inicio_1t)
    const hasta = (segundo ? hora(r.fin) : hora(r.fin_1t) ?? hora(r.fin)) ?? ahora
    const base = segundo ? MINUTOS_POR_TIEMPO : 0
    const segundos = Math.max(0, Math.floor((hasta - desde) / 1000))
    const dos = (n) => String(n).padStart(2, '0')
    if (segundos < MINUTOS_POR_TIEMPO * 60) {
      const total = base * 60 + segundos
      return `${dos(Math.floor(total / 60))}:${dos(total % 60)}`
    }
    const extra = segundos - MINUTOS_POR_TIEMPO * 60
    return `${base + MINUTOS_POR_TIEMPO}+${dos(Math.floor(extra / 60))}:${dos(extra % 60)}`
  }

  function moverRelojes() {
    document.querySelectorAll('[data-reloj]').forEach((reloj) => {
      try {
        // La hora del servidor viene con la página: el reloj no depende de que este equipo tenga la hora bien puesta.
        reloj.datosDelReloj ||= { ...JSON.parse(reloj.dataset.reloj), llegada: Date.now() }
        const { reloj: marcas, ahora, llegada } = reloj.datosDelReloj
        const texto = reloj.querySelector('[data-reloj-texto]')
        const nuevo = textoDelReloj(marcas, ahora + (Date.now() - llegada))
        if (texto && nuevo && texto.textContent !== nuevo) texto.textContent = nuevo
      } catch {
        /* datos ilegibles: se queda el texto que trajo el servidor */
      }
    })
  }
  setInterval(moverRelojes, 1000)

  document.addEventListener('DOMContentLoaded', () => {
    iniciarDeslizables()
    iniciarRecordados()
    mostrarAvisos()
    moverRelojes()
    enfocarLector()
  })

  // Páginas que se actualizan solas, salvo que la persona esté escribiendo o tenga una ventana abierta.
  let ultimo = Date.now()
  setInterval(async () => {
    const main = document.querySelector('main[data-refrescar]')
    if (!main || document.hidden || document.querySelector('dialog[open]')) return
    if (Date.now() - ultimo < Number(main.dataset.refrescar) * 1000) return
    if (main.contains(document.activeElement) && document.activeElement.matches('input, select, textarea')) return
    ultimo = Date.now()
    try {
      const r = await fetch(location.href, { credentials: 'same-origin', headers: { 'X-Requested-With': 'fetch' } })
      if (r.ok && !new URL(r.url).pathname.startsWith('/panel/entrar')) reemplazarMain(await r.text())
    } catch {
      /* sin conexión: se reintenta en el próximo ciclo */
    }
  }, 2000)
})()

// Añadir inhabilitación (Mesa): país → equipo → jugador. Los jugadores vienen agrupados por equipo (`optgroup` con su país y su equipo); al elegir el país
// el equipo ofrece solo los de ese país, y al elegir el equipo el jugador ofrece solo los de ese equipo. Sin JS se elige el jugador de la lista agrupada.
document.querySelectorAll('[data-inhabilitar]').forEach((form) => {
  const pais = form.querySelector('[data-sel-pais]')
  const equipo = form.querySelector('[data-sel-equipo]')
  const jugador = form.querySelector('[data-sel-jugador]')
  if (!pais || !equipo || !jugador) return
  const opcionesEquipo = [...equipo.querySelectorAll('option[data-pais]')]
  const grupos = [...jugador.querySelectorAll('optgroup')]
  const vacioJugador = jugador.querySelector('option[value=""]')
  const sinJugadores = document.createElement('option')
  sinJugadores.disabled = true
  sinJugadores.textContent = 'No hay jugadores registrados aquí'
  function filtrar(cambio) {
    if (cambio === 'pais') {
      const visibles = opcionesEquipo.filter((o) => !pais.value || o.dataset.pais === pais.value)
      equipo.replaceChildren(equipo.querySelector('option[value=""]'), ...visibles)
      // Un país con un solo equipo (un solo deporte): ya queda elegido.
      equipo.value = pais.value && visibles.length === 1 ? visibles[0].value : ''
    }
    const visibles = grupos.filter((g) => (!pais.value || g.dataset.pais === pais.value) && (!equipo.value || g.dataset.equipo === equipo.value))
    jugador.replaceChildren(vacioJugador, ...(visibles.length ? visibles : [sinJugadores]))
    jugador.value = ''
  }
  pais.addEventListener('change', () => filtrar('pais'))
  equipo.addEventListener('change', () => filtrar('equipo'))
})

// La × de un formulario plegable (`<button data-cerrar-details>`): lo cierra
document.addEventListener('click', (e) => {
  const boton = e.target.closest('[data-cerrar-details]')
  const d = boton && boton.closest('details')
  if (!d) return
  d.removeAttribute('open')
  d.querySelector('summary')?.focus()
})

// Llaves de la eliminatoria en el celular (Competición): el botón de una fase muestra solo esa fase
document.addEventListener('click', (e) => {
  const boton = e.target.closest('[data-llave-fase]')
  const raiz = boton && boton.closest('[data-llave]')
  if (!raiz) return
  raiz.querySelectorAll('[data-llave-fase]').forEach((b) => (b === boton ? b.setAttribute('aria-current', 'true') : b.removeAttribute('aria-current')))
  raiz.querySelectorAll('[data-llave-panel]').forEach((p) => { p.hidden = p.dataset.llavePanel !== boton.dataset.llaveFase })
})

// Desplegable de estado de la Mesa: se cierra al tocar fuera o con Escape (al elegir una opción la página se recarga sola)
document.addEventListener('click', (e) => {
  document.querySelectorAll('details.filtro-desplegable[open]').forEach((d) => {
    if (!d.contains(e.target)) d.removeAttribute('open')
  })
})
document.addEventListener('keydown', (e) => {
  if (e.key !== 'Escape') return
  document.querySelectorAll('details.filtro-desplegable[open]').forEach((d) => d.removeAttribute('open'))
})
