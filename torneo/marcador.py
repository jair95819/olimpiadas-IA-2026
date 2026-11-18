"""Formularios para registrar el marcador de un partido sin editar JSON a mano.

Cada deporte tiene un formulario con sus campos simples y listas de filas (fútbol: incidencias;
vóley: parciales por set e incidencias). Al guardar se arma el `detalle` y se pasa
por `Partido.save()`, que lo valida igual que cualquier otra vía.
"""

from django import forms
from django.core.exceptions import ValidationError
from django.forms import formset_factory
from django.utils import timezone

from . import detalle as dj
from . import reglas
from . import reloj as reloj_futbol
from .models import Partido


def entero(etiqueta, minimo=0, maximo=None):
    return forms.IntegerField(label=etiqueta, min_value=minimo, max_value=maximo)


# --- filas ----------------------------------------------------------------

EN_BLANCO = ('', '———')  # las filas vacías no deben traer nada preseleccionado, o se creerían llenadas


class FilaForm(forms.Form):
    def __init__(self, *args, lados, convocados=(), **kwargs):
        super().__init__(*args, **kwargs)
        self.convocados = convocados  # [(lado, Jugador)] de la alineación; solo lo usan las incidencias
        if 'equipo' in self.fields:
            self.fields['equipo'].choices = [EN_BLANCO, *lados]


ETIQUETAS = {
    'EXPULSION': 'Expulsión', 'DESCALIFICACION': 'Descalificación', 'TIEMPO': 'Tiempo muerto',
    'PENAL': 'Gol de penal', 'PENAL_SANCIONADO': 'Penal', 'ANULACION': 'Anulación',
}


class IncidenciaForm(FilaForm):
    """Una incidencia. Cada deporte añade su «cuándo» y los tipos que admite."""

    tipos = ()
    equipo = forms.ChoiceField(choices=[])
    tipo = forms.ChoiceField(choices=[])
    # Salen de la alineación del partido; se guarda el id. Sin jugador, la incidencia queda anónima.
    jugador = forms.TypedChoiceField(
        label='Jugador (en un cambio, el que sale)', choices=[], required=False, coerce=int, empty_value=None,
    )
    entra = forms.TypedChoiceField(label='Entra (solo en un cambio)', choices=[], required=False, coerce=int, empty_value=None)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.lado_de = {j.id: lado for lado, j in self.convocados}
        self.fields['tipo'].choices = [EN_BLANCO, *((t, ETIQUETAS.get(t, t.capitalize())) for t in self.tipos)]
        jugadores = [EN_BLANCO, *((j.id, f'{lado} · {j}') for lado, j in self.convocados)]
        for campo in ('jugador', 'entra', 'asistencia'):
            if campo in self.fields:
                self.fields[campo].choices = jugadores

    def clean(self):
        datos = super().clean()
        equipo = datos.get('equipo')
        for campo in ('jugador', 'entra', 'asistencia'):
            if (jugador := datos.get(campo)) and equipo and self.lado_de[jugador] != equipo:
                self.add_error(campo, 'Ese jugador es del otro equipo.')
        if datos.get('asistencia'):
            if datos.get('tipo') != 'GOL':
                self.add_error('asistencia', 'Solo un gol lleva asistencia.')
            elif not datos.get('jugador'):
                self.add_error('asistencia', 'Un gol con asistencia necesita al goleador (Jugador).')
            elif datos['asistencia'] == datos['jugador']:
                self.add_error('asistencia', 'El goleador y quien da la asistencia deben ser distintos.')
        if datos.get('tipo') == 'CAMBIO' and not (datos.get('jugador') and datos.get('entra')):
            self.add_error('entra', 'Un cambio necesita al que sale (Jugador) y al que entra.')
        elif datos.get('tipo') != 'CAMBIO' and datos.get('entra'):
            self.add_error('entra', 'Solo un cambio lleva jugador que entra.')
        return datos


class IncidenciaFutbolForm(IncidenciaForm):
    tipos = dj.TIPOS_FUTBOL
    # Al registrar con los botones el minuto sale del reloj; aquí se corrige a mano (dos tiempos de 15; lo que pase del 15 o del
    # 30 es tiempo adicional).
    minuto = entero('Minuto', 0, reloj_futbol.MINUTOS_DE_PARTIDO)
    adicional = forms.IntegerField(
        label='Adicional (solo pasado el 15 o el 30)', min_value=1, max_value=reloj_futbol.MAX_ADICIONAL, required=False,
    )
    # Solo en un gol: quien dio el pase. Alimenta la tabla de asistencias.
    asistencia = forms.TypedChoiceField(label='Asistencia (solo en un gol)', choices=[], required=False, coerce=int, empty_value=None)
    # Anular con los botones deja la incidencia marcada y anota una ANULACION; aquí se pueden corregir a mano (no se pierden al guardar).
    anulada = forms.BooleanField(label='Anulada', required=False)
    anula = forms.ChoiceField(label='Anula (solo en una anulación)', choices=[('', '———'), *((t, ETIQUETAS.get(t, t.capitalize())) for t in dj.INCIDENCIAS_FUTBOL)], required=False)
    razon = forms.ChoiceField(label='Razón (solo en una anulación)', choices=[('', '———'), *dj.RAZONES_ANULACION.items()], required=False)
    field_order = ['equipo', 'tipo', 'minuto', 'adicional', 'jugador', 'entra', 'asistencia', 'anulada', 'anula', 'razon']


class IncidenciaVoleyForm(IncidenciaForm):
    tipos = dj.INCIDENCIAS_VOLEY
    set = entero('Set', 1, reglas.SETS_MAXIMOS)
    puntos_a = entero('Puntos A (en ese momento)')
    puntos_b = entero('Puntos B (en ese momento)')
    field_order = ['equipo', 'tipo', 'set', 'puntos_a', 'puntos_b', 'jugador', 'entra']


class ParcialForm(FilaForm):
    set = entero('Set', 1)
    puntos_a = entero('Puntos A')
    puntos_b = entero('Puntos B')


# --- cabecera por deporte -------------------------------------------------

class FutbolForm(forms.Form):
    goles_a = entero('Goles A')
    goles_b = entero('Goles B')


class VoleyForm(forms.Form):
    """Sin campos: sets ganados y set actual se calculan desde los parciales."""


class Lista:
    """Una lista de filas que se edita en la pantalla (incidencias, parciales). `prefijo` separa sus formularios."""

    def __init__(self, clave, fila, titulo, prefijo, ordenar):
        self.clave, self.titulo, self.prefijo, self.ordenar = clave, titulo, prefijo, ordenar
        self.formset = formset_factory(fila, extra=2, can_delete=True)

    def armar(self, filas):
        filas = [{k: v for k, v in f.items() if v not in ('', None) and v is not False} for f in filas]  # sin vacíos ni casillas sin marcar (el 0 sí cuenta)
        return sorted(filas, key=self.ordenar)


class Deporte:
    def __init__(self, form, listas):
        self.form, self.listas = form, listas

    def armar(self, cabecera, filas, fase_tipo):
        """`filas`: {clave de la lista: filas ya limpias}."""
        return {**cabecera, **{lista.clave: lista.armar(filas[lista.clave]) for lista in self.listas}}


class Voley(Deporte):
    def armar(self, cabecera, filas, fase_tipo):
        d = super().armar(cabecera, filas, fase_tipo)
        r = reglas.resumen_voley(d['parciales'], fase_tipo)  # puede lanzar ValidationError
        return {
            'set_actual': r['set_actual'], 'sets_a': r['sets_a'], 'sets_b': r['sets_b'],
            'parciales': d['parciales'], 'incidencias': d['incidencias'],
        }


DEPORTES = {
    'futbol': Deporte(FutbolForm, [
        Lista('incidencias', IncidenciaFutbolForm, 'Incidencias', 'f', ordenar=lambda f: (f['minuto'], f.get('adicional', 0))),
    ]),
    'voley': Voley(VoleyForm, [
        Lista('parciales', ParcialForm, 'Parciales por set', 'f', ordenar=lambda f: f['set']),
        Lista('incidencias', IncidenciaVoleyForm, 'Incidencias', 'i', ordenar=lambda f: (f['set'], f['puntos_a'] + f['puntos_b'])),
    ]),
}


# --- general --------------------------------------------------------------

class GeneralForm(forms.Form):
    estado = forms.ChoiceField(choices=Partido.Estado.choices)
    walkover = forms.ChoiceField(label='Walkover: gana', required=False)
    notas_arbitro = forms.CharField(label='Notas del árbitro', required=False, widget=forms.Textarea(attrs={'rows': 2}))
    desempate = forms.ChoiceField(label='Ganador si hay empate (por ejemplo, penales)', required=False)

    def __init__(self, *args, lados, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['walkover'].choices = [('', 'Sin walkover'), *lados]
        self.fields['desempate'].choices = [('', 'Sin definir'), *lados]


class Marcador:
    """Los formularios de un partido, ya con sus valores actuales o los enviados."""

    def __init__(self, partido, data=None):
        self.partido = partido
        self.deporte = DEPORTES[partido.tipo_deporte]
        d = partido.detalle or dj.plantilla(partido.tipo_deporte)
        con_walkover = dj.es_walkover(d)
        base = dj.plantilla(partido.tipo_deporte) if con_walkover else d
        self.lados = [('A', f'A · {partido.equipo_a.pais}'), ('B', f'B · {partido.equipo_b.pais}')]
        self.convocados = [
            ('A' if a.jugador.equipo_id == partido.equipo_a_id else 'B', a.jugador)
            for a in partido.alineacion.select_related('jugador')
            if a.jugador.equipo_id in (partido.equipo_a_id, partido.equipo_b_id)
        ]

        desempate = ''
        if partido.ganador_id and dj.lado_ganador(partido.tipo_deporte, d) is None:
            desempate = 'A' if partido.ganador_id == partido.equipo_a_id else 'B'
        self.general = GeneralForm(
            data, prefix='g', lados=self.lados,
            initial={
                'estado': partido.estado,
                'walkover': d['walkover'] if con_walkover else '',
                'notas_arbitro': d.get('notas_arbitro', ''),
                'desempate': desempate,
            },
        )
        self.cabecera = self.deporte.form(
            data, prefix='d', initial={k: base[k] for k in self.deporte.form.base_fields}
        )
        self.listas = [
            (lista, lista.formset(
                data, prefix=lista.prefijo, initial=base.get(lista.clave, []),
                form_kwargs={'lados': self.lados, 'convocados': self.convocados},
            ))
            for lista in self.deporte.listas
        ]

    @property
    def ayuda(self):
        if self.partido.tipo_deporte != 'voley':
            return ''
        a, b, c = reglas.OBJETIVO_SET[self.partido.fase_grupo.tipo]
        return (
            f'Al mejor de 3 sets: los dos primeros a {a} puntos y el tercero a {c}, siempre con 2 de ventaja. '
            'Sets ganados y set actual se calculan solos. Un set sin terminar debe ser el último.'
        )

    @property
    def cuando_ayuda(self):
        if self.partido.tipo_deporte != 'voley':
            return ''
        return 'En vóley, cada incidencia lleva el set y el marcador de ese set en ese momento.'

    def guardar(self):
        if not self.general.is_valid():
            return False
        g = self.general.cleaned_data
        if g['walkover']:
            detalle = {'walkover': g['walkover']}
            if g['notas_arbitro']:
                detalle['notas_arbitro'] = g['notas_arbitro']
        else:
            # Se evalúan todos para mostrar todos los errores a la vez.
            if not all([self.cabecera.is_valid(), *(formset.is_valid() for _, formset in self.listas)]):
                return False
            filas = {
                lista.clave: [
                    {k: v for k, v in f.cleaned_data.items() if k != 'DELETE'}
                    for f in formset.forms if f.cleaned_data and not f.cleaned_data.get('DELETE')
                ]
                for lista, formset in self.listas
            }
            try:
                detalle = self.deporte.armar(self.cabecera.cleaned_data, filas, self.partido.fase_grupo.tipo)
            except ValidationError as e:
                for mensaje in e.messages:
                    self.general.add_error(None, mensaje)
                return False
            if self.partido.tipo_deporte == 'futbol':
                # El reloj no se edita aquí: se conserva, ajustado al estado que se eligió (en vivo lo tiene corriendo, finalizado
                # detenido, programado ninguno).
                antes = None if dj.es_walkover(self.partido.detalle) else self.partido.detalle.get('reloj')
                marcas = reloj_futbol.alinear(antes, g['estado'], timezone.now())
                if marcas:
                    detalle['reloj'] = marcas

        p = self.partido
        p.estado, p.detalle = g['estado'], detalle
        p.ganador = None  # se recalcula del resultado, salvo desempate explícito
        if g['desempate']:
            p.ganador = p.equipo_a if g['desempate'] == 'A' else p.equipo_b
        try:
            p.save()
        except ValidationError as e:
            for mensaje in e.messages:
                self.general.add_error(None, mensaje)
            return False
        return True
