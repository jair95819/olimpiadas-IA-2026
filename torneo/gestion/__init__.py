"""Operaciones de la Mesa de Control sobre un partido: iniciar, anotar goles e incidencias con un botón, sumar puntos
de vóley, llevar el reloj de fútbol (dos tiempos de 15 minutos, `torneo/reloj.py`), finalizar, validar a los jugadores
escaneando su DNI o código y registrar los cambios que envían los capitanes.

Cada operación arma el nuevo `detalle` a partir del actual y lo guarda con `Partido.save()`, que lo valida igual que
cualquier otra vía (formas del JSON, reglas de vóley, jugadores en la alineación…). Si algo falla lanza
`ValidationError` y no se guarda nada. Lo que se anota aquí es lo que lee el Livescore.

Repartido por tema; todo se sigue importando desde aquí (`from torneo import gestion`; `gestion.iniciar(...)`):

- `estado`: iniciar, finalizar, reabrir, los dos tiempos y el tiempo adicional (el reloj de fútbol).
- `voley`: el set en juego y los puntos.
- `incidencias`: anotar, quitar y anular incidencias.
- `cancha`: quién está en la cancha y quién en la banca.
- `validacion`: escaneo de DNI o código y validación de las alineaciones.
- `cambios`: los cambios que envían los capitanes.
"""

from .cambios import descartar_cambio, registrar_cambio
from .cancha import cancha_y_banca
from .estado import finalizar, finalizar_primer_tiempo, iniciar, iniciar_segundo_tiempo, reabrir, tiempo_adicional
from .incidencias import GOLES, OTRO, SOLO_EN_CANCHA, agregar_incidencia, anular_incidencia, quitar_incidencia, token_de
from .validacion import Escaneo, escanear, quitar_validacion, quitar_verificacion, verificar
from .voley import punto_voley, set_en_juego

__all__ = [
    'Escaneo', 'GOLES', 'OTRO', 'SOLO_EN_CANCHA', 'agregar_incidencia', 'anular_incidencia', 'cancha_y_banca', 'descartar_cambio',
    'escanear', 'finalizar', 'finalizar_primer_tiempo', 'iniciar', 'iniciar_segundo_tiempo', 'punto_voley', 'quitar_incidencia',
    'quitar_validacion', 'quitar_verificacion', 'reabrir', 'registrar_cambio', 'set_en_juego', 'tiempo_adicional', 'token_de', 'verificar',
]
