"""Formularios para registrar el marcador de un partido sin editar JSON a mano.

Cada deporte tiene un formulario con sus campos simples y una lista de filas
(incidencias o parciales). Al guardar se arma el `detalle` y se pasa
por `Partido.save()`, que lo valida igual que cualquier otra vía.
"""

from django import forms
from django.core.exceptions import ValidationError
from django.forms import formset_factory

from . import detalle as dj
from . import reglas
from .models import Partido


def entero(etiqueta, minimo=0, maximo=None):
    return forms.IntegerField(label=etiqueta, min_value=minimo, max_value=maximo)


# --- filas ----------------------------------------------------------------

EN_BLANCO = ('', '———')  # las filas vacías no deben traer nada preseleccionado, o se creerían llenadas


class FilaForm(forms.Form):
    def __init__(self, *args, lados, **kwargs):
        super().__init__(*args, **kwargs)
        if 'equipo' in self.fields:
            self.fields['equipo'].choices = [EN_BLANCO, *lados]


class IncidenciaForm(FilaForm):
    equipo = forms.ChoiceField(choices=[])
    tipo = forms.ChoiceField(choices=[EN_BLANCO, *((t, t.capitalize()) for t in dj.INCIDENCIAS_FUTBOL)])
    minuto = entero('Minuto', 0, 150)
    jugador = forms.CharField(max_length=120, required=False)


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


class Deporte:
    def __init__(self, form, fila, clave, titulo, ordenar=None):
        self.form, self.fila, self.clave, self.titulo, self.ordenar = form, fila, clave, titulo, ordenar
        self.formset = formset_factory(fila, extra=2, can_delete=True)

    def armar(self, cabecera, filas, fase_tipo):
        filas = [{k: v for k, v in f.items() if v not in ('', None)} for f in filas]
        if self.ordenar:
            filas.sort(key=self.ordenar)
        return {**cabecera, self.clave: filas}


class Voley(Deporte):
    def armar(self, cabecera, filas, fase_tipo):
        d = super().armar(cabecera, filas, fase_tipo)
        r = reglas.resumen_voley(d['parciales'], fase_tipo)  # puede lanzar ValidationError
        return {'set_actual': r['set_actual'], 'sets_a': r['sets_a'], 'sets_b': r['sets_b'], 'parciales': d['parciales']}


DEPORTES = {
    'futbol': Deporte(FutbolForm, IncidenciaForm, 'incidencias', 'Incidencias', ordenar=lambda f: f['minuto']),
    'voley': Voley(VoleyForm, ParcialForm, 'parciales', 'Parciales por set', ordenar=lambda f: f['set']),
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
        self.filas = self.deporte.formset(
            data, prefix='f', initial=base[self.deporte.clave], form_kwargs={'lados': self.lados},
        )

    @property
    def ayuda(self):
        if self.partido.tipo_deporte != 'voley':
            return ''
        a, b, c = reglas.OBJETIVO_SET[self.partido.fase_grupo.tipo]
        return (
            f'Al mejor de 3 sets: los dos primeros a {a} puntos y el tercero a {c}, siempre con 2 de ventaja. '
            'Sets ganados y set actual se calculan solos. Un set sin terminar debe ser el último.'
        )

    def guardar(self):
        if not self.general.is_valid():
            return False
        g = self.general.cleaned_data
        if g['walkover']:
            detalle = {'walkover': g['walkover']}
            if g['notas_arbitro']:
                detalle['notas_arbitro'] = g['notas_arbitro']
        else:
            # `&` evalúa los dos para mostrar todos los errores a la vez.
            if not (self.cabecera.is_valid() & self.filas.is_valid()):
                return False
            filas = [f.cleaned_data for f in self.filas.forms if f.cleaned_data and not f.cleaned_data.get('DELETE')]
            filas = [{k: v for k, v in f.items() if k != 'DELETE'} for f in filas]
            try:
                detalle = self.deporte.armar(self.cabecera.cleaned_data, filas, self.partido.fase_grupo.tipo)
            except ValidationError as e:
                for mensaje in e.messages:
                    self.general.add_error(None, mensaje)
                return False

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
