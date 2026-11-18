"""Formulario para registrar la alineación de un partido de fútbol.

Lista a todos los jugadores de los dos equipos y deja elegir, por cada uno, si es titular,
suplente o no está convocado: así no hay que ir añadiendo filas una por una.
"""

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction

from . import detalle as dj
from .models import Alineacion

ROLES = [('', 'No convocado'), ('titular', 'Titular'), ('suplente', 'Suplente')]


class AlineacionForm(forms.Form):
    def __init__(self, partido, data=None):
        super().__init__(data, prefix='a')
        self.partido = partido
        self.actual = {a.jugador_id: a for a in partido.alineacion.select_related('jugador')}
        self.equipos = []  # [(equipo, [campo de cada jugador])]
        for equipo in (partido.equipo_a, partido.equipo_b):
            campos = []
            for j in equipo.jugadores.all():
                a = self.actual.get(j.id)
                self.fields[f'j{j.id}'] = forms.ChoiceField(
                    label=str(j), choices=ROLES, required=False,
                    initial='' if a is None else 'titular' if a.titular else 'suplente',
                )
                campos.append(self[f'j{j.id}'])
            self.equipos.append((equipo, campos))

    def guardar(self):
        if not self.is_valid():
            return False
        deseados = {int(nombre[1:]): rol for nombre, rol in self.cleaned_data.items() if rol}

        # Quien ya tiene incidencias en el marcador no puede salir de la lista: quedarían apuntando a nadie.
        con_incidencias = (dj.jugadores_en_incidencias(self.partido.detalle) & self.actual.keys()) - deseados.keys()
        if con_incidencias:
            nombres = ', '.join(sorted(self.actual[i].jugador.nombre for i in con_incidencias))
            self.add_error(None, f'No se puede quitar a {nombres}: tiene incidencias en el marcador. Quítalas primero.')
            return False

        try:
            with transaction.atomic():
                self.partido.alineacion.exclude(jugador_id__in=deseados).delete()
                for jugador_id, rol in deseados.items():
                    Alineacion.objects.update_or_create(
                        partido=self.partido, jugador_id=jugador_id, defaults={'titular': rol == 'titular'},
                    )
        except ValidationError as e:
            for mensaje in e.messages:
                self.add_error(None, mensaje)
            return False
        return True
