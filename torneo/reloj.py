"""Reloj de un partido de fútbol: dos tiempos de 15 minutos (30 de juego) y tiempo adicional.

Vive en `Partido.detalle['reloj']` como marcas de hora, no como un contador: no hay nada corriendo en el servidor, el minuto
se calcula al vuelo con la hora de ahora. La misma regla la repiten `frontend/lib/partido/reloj.ts` (Livescore) y
`panel/static/panel/panel.js` (la Mesa), y los tres deben coincidir.

- Tiempo 1: desde `inicio_1t` hasta que la Mesa lo finaliza (`fin_1t`).
- Entretiempo: entre `fin_1t` e `inicio_2t`.
- Tiempo 2: desde `inicio_2t` hasta que la Mesa finaliza el partido (`fin`).
- Si un tiempo pasa de los 15 minutos y la Mesa aún no lo finalizó, el reloj sigue en tiempo adicional: 15+1', 15+2'…
  (30+1' en el segundo). `adicional_1t` y `adicional_2t` son los minutos que anunció el árbitro: la Mesa los configura, pero
  quien detiene el reloj es ella al pulsar «Finalizar».
- El reloj se muestra con segundos: «07:32»; en tiempo adicional, «15+00:30» (los segundos que van pasados los 15:00); el
  segundo tiempo sigue desde el 15:00.
- Las incidencias llevan el minuto que está en juego (a los 07:32 es el 8'), como en el fútbol. Cada una guarda `minuto`
  (hasta 15 en el primer tiempo y hasta 30 en el segundo) y, si cae en tiempo adicional, `adicional`.
"""

from datetime import datetime

from django.core.exceptions import ValidationError

MINUTOS_POR_TIEMPO = 15
MINUTOS_DE_PARTIDO = 2 * MINUTOS_POR_TIEMPO
MAX_ADICIONAL = 15  # lo que puede anunciar el árbitro; más que un tiempo entero sería un error de dedo

SIN_INICIAR, PRIMER_TIEMPO, ENTRETIEMPO, SEGUNDO_TIEMPO, TERMINADO = (
    'sin_iniciar', 'primer_tiempo', 'entretiempo', 'segundo_tiempo', 'terminado',
)
ETIQUETAS = {
    SIN_INICIAR: 'Sin iniciar', PRIMER_TIEMPO: '1T', ENTRETIEMPO: 'Entretiempo', SEGUNDO_TIEMPO: '2T', TERMINADO: 'Final',
}
CLAVES = ('inicio_1t', 'fin_1t', 'inicio_2t', 'fin', 'adicional_1t', 'adicional_2t')
MARCAS = CLAVES[:4]


def a_texto(momento):
    return momento.isoformat()


def nuevo(ahora):
    """Un reloj recién iniciado: el primer tiempo corre desde `ahora`."""
    return {'inicio_1t': a_texto(ahora), 'fin_1t': None, 'inicio_2t': None, 'fin': None, 'adicional_1t': 0, 'adicional_2t': 0}


def _momento(texto):
    return datetime.fromisoformat(texto) if texto else None


def periodo(reloj):
    if not reloj or not reloj['inicio_1t']:
        return SIN_INICIAR
    if reloj['fin']:
        return TERMINADO
    if reloj['inicio_2t']:
        return SEGUNDO_TIEMPO
    return ENTRETIEMPO if reloj['fin_1t'] else PRIMER_TIEMPO


def _corrido(reloj, ahora):
    """(base, segundos): los minutos jugados antes del tiempo en curso (0 o 15) y los segundos corridos en él.
    Detenido (entretiempo o terminado), cuenta hasta la hora en que se detuvo."""
    if reloj['inicio_2t']:
        desde, hasta, base = _momento(reloj['inicio_2t']), _momento(reloj['fin']) or ahora, MINUTOS_POR_TIEMPO
    else:
        desde, hasta, base = _momento(reloj['inicio_1t']), _momento(reloj['fin_1t']) or _momento(reloj['fin']) or ahora, 0
    return base, max(0, int((hasta - desde).total_seconds()))


def minuto(reloj, ahora):
    """(minuto, adicional) en `ahora`: (16, 0) es el 16'; (15, 2) es el 15+2'. Detenido, el de la hora en que se detuvo."""
    if periodo(reloj) == SIN_INICIAR:
        return 0, 0
    base, segundos = _corrido(reloj, ahora)
    jugado = base + segundos // 60 + 1
    tope = base + MINUTOS_POR_TIEMPO
    return (jugado, 0) if jugado <= tope else (tope, jugado - tope)


def texto_de(min_, adicional=0):
    """«23'» o, en tiempo adicional, «15+2'»: el minuto de una incidencia."""
    return f"{min_}+{adicional}'" if adicional else f"{min_}'"


def texto_reloj(base, segundos):
    """El reloj con segundos: «07:32»; pasados los 15:00 de un tiempo, «15+00:30» (30 en el segundo)."""
    tope = MINUTOS_POR_TIEMPO * 60
    if segundos < tope:
        total = base * 60 + segundos
        return f'{total // 60:02d}:{total % 60:02d}'
    extra = segundos - tope
    return f'{base + MINUTOS_POR_TIEMPO}+{extra // 60:02d}:{extra % 60:02d}'


def estado(reloj, ahora):
    """Todo lo que una pantalla necesita: el período, el minuto en juego y el texto del reloj («07:32», «15+00:30», «Entretiempo»)."""
    p = periodo(reloj)
    m, extra = minuto(reloj, ahora)
    return {
        'periodo': p, 'etiqueta': ETIQUETAS[p], 'minuto': m, 'adicional': extra,
        'texto': '' if p == SIN_INICIAR else 'Entretiempo' if p == ENTRETIEMPO else texto_reloj(*_corrido(reloj, ahora)),
        # Lo que anunció el árbitro para el tiempo en que está (en el entretiempo, el que acaba de terminar).
        'anunciado': reloj[f'adicional_{2 if p in (SEGUNDO_TIEMPO, TERMINADO) else 1}t'] if reloj and m else 0,
    }


# --- hitos: lo que va marcando el reloj en la lista de incidencias -----------

HITOS = {
    'INICIO_1T': 'Inicio del partido', 'FIN_1T': 'Fin del primer tiempo',
    'INICIO_2T': 'Inicio del segundo tiempo', 'FIN': 'Fin del partido',
}


def hitos(reloj):
    """Los hitos que ya ocurrieron, en orden: [{'clave', 'etiqueta', 'texto', 'minuto', 'adicional', 'peso'}].

    `texto` es la hora del reloj en ese momento («00:00», «15+00:40»). `minuto`/`adicional`/`peso` sirven para colocarlos
    entre las incidencias: lo que empieza (peso -1) va antes de las incidencias de ese minuto y lo que termina (peso 1) después.
    """
    if periodo(reloj) == SIN_INICIAR:
        return []

    def hito(clave, base, segundos, peso):
        jugado = base + segundos // 60 + 1
        tope = base + MINUTOS_POR_TIEMPO
        minuto_, adicional = (jugado, 0) if jugado <= tope else (tope, jugado - tope)
        return {'clave': clave, 'etiqueta': HITOS[clave], 'texto': texto_reloj(base, segundos), 'minuto': minuto_, 'adicional': adicional, 'peso': peso}

    inicio_1t = _momento(reloj['inicio_1t'])
    lista = [{**hito('INICIO_1T', 0, 0, -1), 'minuto': 0}]
    if reloj['fin_1t']:
        lista.append(hito('FIN_1T', 0, int((_momento(reloj['fin_1t']) - inicio_1t).total_seconds()), 1))
    if reloj['inicio_2t']:
        lista.append(hito('INICIO_2T', MINUTOS_POR_TIEMPO, 0, -1))
    if reloj['fin']:
        fin = _momento(reloj['fin'])
        if reloj['inicio_2t']:
            lista.append(hito('FIN', MINUTOS_POR_TIEMPO, int((fin - _momento(reloj['inicio_2t'])).total_seconds()), 1))
        else:
            # terminó en el primer tiempo (o en el entretiempo, donde el reloj ya estaba detenido)
            lista.append(hito('FIN', 0, int(((_momento(reloj['fin_1t']) or fin) - inicio_1t).total_seconds()), 1))
    return lista


# --- transiciones: las que hace la Mesa con botones -------------------------

def finalizar_primer_tiempo(reloj, ahora):
    if periodo(reloj) != PRIMER_TIEMPO:
        raise ValidationError('El primer tiempo no está en juego.')
    return {**reloj, 'fin_1t': a_texto(ahora)}


def iniciar_segundo_tiempo(reloj, ahora):
    if periodo(reloj) != ENTRETIEMPO:
        raise ValidationError('El segundo tiempo empieza después de finalizar el primero.')
    return {**reloj, 'inicio_2t': a_texto(ahora)}


def finalizar(reloj, ahora):
    """Detiene el reloj: el partido terminó (en el tiempo que estuviera)."""
    if periodo(reloj) in (SIN_INICIAR, TERMINADO):
        return reloj
    return {**reloj, 'fin': a_texto(ahora)}


def reanudar(reloj, ahora):
    """Al reabrir un partido terminado el reloj sigue donde se detuvo: lo que estuvo cerrado no cuenta."""
    if periodo(reloj) != TERMINADO:
        return reloj
    pausa = ahora - _momento(reloj['fin'])
    if reloj['inicio_2t']:
        return {**reloj, 'fin': None, 'inicio_2t': a_texto(_momento(reloj['inicio_2t']) + pausa)}
    if not reloj['fin_1t']:  # terminó dentro del primer tiempo
        return {**reloj, 'fin': None, 'inicio_1t': a_texto(_momento(reloj['inicio_1t']) + pausa)}
    return {**reloj, 'fin': None}  # terminó en el entretiempo: sigue ahí


def con_adicional(reloj, tiempo, minutos):
    """Los minutos que anunció el árbitro para el tiempo 1 o 2."""
    if tiempo not in (1, 2):
        raise ValidationError('Elige el tiempo (1 o 2).')
    if not 0 <= minutos <= MAX_ADICIONAL:
        raise ValidationError(f'El tiempo adicional va de 0 a {MAX_ADICIONAL} minutos.')
    return {**reloj, f'adicional_{tiempo}t': minutos}


def alinear(reloj, estado_partido, ahora):
    """El reloj que corresponde a un partido cuyo estado se cambió a mano (Edición completa): programado no tiene reloj;
    en vivo lo tiene corriendo; finalizado lo tiene detenido (si tenía)."""
    if estado_partido == 'programado':
        return None
    if reloj is None:
        return nuevo(ahora) if estado_partido == 'en_vivo' else None
    if estado_partido == 'finalizado':
        return finalizar(reloj, ahora)
    return reanudar(reloj, ahora)


# --- forma -----------------------------------------------------------------

def validar(reloj):
    """La forma del reloj dentro de `detalle`: claves exactas, horas con zona y que las marcas vayan en orden."""
    if not isinstance(reloj, dict):
        raise ValidationError('«reloj» debe ser un objeto JSON.')
    if reloj.keys() != set(CLAVES):
        raise ValidationError(f'«reloj» debe tener exactamente las claves {list(CLAVES)}.')
    momentos = []
    for clave in MARCAS:
        valor = reloj[clave]
        if valor is None:
            momentos.append(None)
            continue
        try:
            momento = datetime.fromisoformat(valor)
        except (TypeError, ValueError):
            raise ValidationError(f'«reloj.{clave}» debe ser una hora ISO 8601 o null.')
        if momento.tzinfo is None:
            raise ValidationError(f'«reloj.{clave}» debe llevar zona horaria.')
        momentos.append(momento)
    inicio_1t, fin_1t, inicio_2t, fin = momentos
    if (fin_1t or inicio_2t or fin) and not inicio_1t:
        raise ValidationError('«reloj»: el partido no puede avanzar sin haber iniciado el primer tiempo.')
    if inicio_2t and not fin_1t:
        raise ValidationError('«reloj»: el segundo tiempo empieza después de finalizar el primero.')
    en_orden = [m for m in (inicio_1t, fin_1t, inicio_2t, fin) if m]
    if en_orden != sorted(en_orden):
        raise ValidationError('«reloj»: las horas deben ir en orden (inicio, fin del primer tiempo, segundo tiempo, fin).')
    for clave in ('adicional_1t', 'adicional_2t'):
        valor = reloj[clave]
        if isinstance(valor, bool) or not isinstance(valor, int) or not 0 <= valor <= MAX_ADICIONAL:
            raise ValidationError(f'«reloj.{clave}» debe ser un entero entre 0 y {MAX_ADICIONAL}.')
