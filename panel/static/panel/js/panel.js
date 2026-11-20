/*
  Panel de la Mesa de Control y del capitán: lo mínimo para operar un partido en vivo sin recargar la página. Es un módulo ES (sin empaquetador): cada
  tema vive en su archivo y aquí solo se conecta todo.

  - `avisos`: pop-ups de éxito y de error.
  - `dialogos`: las ventanas (<dialog>) para anotar incidencias y anularlas.
  - `formularios`: los formularios `data-rapido` se envían por fetch y la página se actualiza con la respuesta.
  - `refresco`: las páginas con `data-refrescar` se actualizan solas.
  - `lector`: la validación por escaneo (lector de códigos de barras y cámara).
  - `desliza`: las filas `[data-desliza]` en una sola línea, que se deslizan.
  - `plegables`: lo que se pliega (`data-recordar`, la × de un formulario, los desplegables de filtro).
  - `reloj`: los relojes de fútbol, que se mueven cada segundo.
  - `llaves`: los botones de fase de las llaves del celular.
  - `inhabilitar`: el formulario de inhabilitación de la Mesa (país → equipo → jugador).

  Sin este archivo los formularios siguen funcionando como envíos normales; solo las ventanas de incidencia y el lector lo necesitan.
*/

import { mostrarAvisos } from './avisos.js'
import { iniciarDeslizables } from './desliza.js'
import { iniciarDialogos } from './dialogos.js'
import { iniciarFormularios } from './formularios.js'
import { iniciarInhabilitar } from './inhabilitar.js'
import { enfocarLector, iniciarLector } from './lector.js'
import { iniciarLlaves } from './llaves.js'
import { iniciarPlegables, iniciarRecordados } from './plegables.js'
import { iniciarRefresco } from './refresco.js'
import { iniciarRelojes, moverRelojes } from './reloj.js'

iniciarDialogos()
iniciarFormularios()
iniciarLector()
iniciarPlegables()
iniciarLlaves()
iniciarInhabilitar()
iniciarRelojes()
iniciarRefresco()

document.addEventListener('DOMContentLoaded', () => {
  iniciarDeslizables()
  iniciarRecordados()
  mostrarAvisos()
  moverRelojes()
  enfocarLector()
})
