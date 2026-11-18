"""Formulario para registrar la alineación de un partido (fútbol o vóley).

Lista a todos los jugadores de los dos equipos y deja elegir, por cada uno, si es titular,
suplente o no está convocado: así no hay que ir añadiendo filas una por una.

Reglas del torneo:
- Un jugador que la Mesa de Control ya validó (escaneando su DNI o código) queda bloqueado: no se puede cambiar ni quitar
  hasta que la Mesa le quite la validación. Un equipo con la alineación validada (todos sus jugadores validados) no
  admite ningún cambio.
- Un jugador inhabilitado (lesionado) no se puede convocar; si ya estaba convocado, sigue hasta que se le quite.
"""

from dataclasses import dataclass

from django import forms
from django.core.exceptions import ValidationError
from django.db import transaction

from . import detalle as dj
from .models import Alineacion

ROLES = [('', 'No convocado'), ('titular', 'Titular'), ('suplente', 'Suplente')]


@dataclass
class EquipoAlineado:
    """Un equipo en el formulario: sus campos (uno por jugador) y su validación, si ya la tiene."""

    equipo: object
    campos: list
    verificacion: object = None

    @property
    def verificada(self):
        return self.verificacion is not None

    @property
    def convocados(self):
        return sum(1 for c in self.campos if c.value())

    @property
    def validados(self):
        return sum(1 for c in self.campos if c.field.validado)

    @property
    def sin_identificacion(self):
        """Convocados sin DNI ni código: la Mesa no podrá validarlos escaneando."""
        return [c.field.jugador for c in self.campos if c.value() and not (c.field.jugador.dni or c.field.jugador.codigo)]


class AlineacionForm(forms.Form):
    """`equipos`: los equipos que se editan (los dos del partido para la Mesa; solo el suyo para un capitán)."""

    def __init__(self, partido, data=None, equipos=None):
        super().__init__(data, prefix='a')
        self.partido = partido
        self.actual = {a.jugador_id: a for a in partido.alineacion.select_related('jugador')}
        self.validados = {i for i, a in self.actual.items() if a.validado}
        verificaciones = {v.equipo_id: v for v in partido.verificaciones.select_related('verificada_por')}
        self.verificados = set(verificaciones)
        self.equipo_de = {}  # id de jugador -> id de su equipo
        self.equipos = []
        for equipo in equipos or (partido.equipo_a, partido.equipo_b):
            campos = []
            for j in equipo.jugadores.all():
                convocado = self.actual.get(j.id)
                self.equipo_de[j.id] = equipo.id
                campo = forms.ChoiceField(
                    label=str(j), choices=ROLES, required=False,
                    initial='' if convocado is None else 'titular' if convocado.titular else 'suplente',
                    # Bloqueado: equipo validado, jugador ya validado, o jugador inhabilitado que no estaba convocado.
                    disabled=equipo.id in self.verificados or j.id in self.validados or (not j.habilitado and convocado is None),
                )
                campo.jugador = j  # las pantallas muestran dorsal y nombre por separado
                campo.validado = j.id in self.validados
                self.fields[f'j{j.id}'] = campo
                campos.append(self[f'j{j.id}'])
            self.equipos.append(EquipoAlineado(equipo, campos, verificaciones.get(equipo.id)))

    def guardar(self):
        if not self.is_valid():
            return False
        # Los campos bloqueados devuelven su valor actual, así que no cambian nada.
        deseados = {int(nombre[1:]): rol for nombre, rol in self.cleaned_data.items() if rol}

        # Quien ya tiene incidencias en el marcador no puede salir de la lista: quedarían apuntando a nadie.
        # (Solo entre los jugadores de este formulario: con un solo equipo, los del rival no se tocan.)
        con_incidencias = (dj.jugadores_en_incidencias(self.partido.detalle) & self.actual.keys() & self.equipo_de.keys()) - deseados.keys()
        if con_incidencias:
            nombres = ', '.join(sorted(self.actual[i].jugador.nombre for i in con_incidencias))
            self.add_error(None, f'No se puede quitar a {nombres}: tiene incidencias en el marcador. Quítalas primero.')
            return False

        editables = {e.equipo.id for e in self.equipos} - self.verificados
        try:
            with transaction.atomic():
                self.partido.alineacion.filter(
                    jugador__equipo_id__in=editables, validado_en__isnull=True,
                ).exclude(jugador_id__in=deseados).delete()
                for jugador_id, rol in deseados.items():
                    if self.equipo_de[jugador_id] in editables and jugador_id not in self.validados:
                        Alineacion.objects.update_or_create(
                            partido=self.partido, jugador_id=jugador_id, defaults={'titular': rol == 'titular'},
                        )
        except ValidationError as e:
            for mensaje in e.messages:
                self.add_error(None, mensaje)
            return False
        return True

    def avisos(self):
        """Mensajes sobre lo que se acaba de guardar: jugadores convocados que no se podrán validar por no tener DNI ni código."""
        # Se lee de nuevo de la base: los campos del formulario todavía muestran lo anterior.
        convocados = Alineacion.objects.filter(
            partido=self.partido, jugador__equipo_id__in=self.equipo_de.values(), jugador__dni__isnull=True, jugador__codigo__isnull=True,
        ).select_related('jugador')
        nombres = ', '.join(a.jugador.nombre for a in convocados)
        if not nombres:
            return []
        return [f'Sin DNI ni código registrado: {nombres}. La Mesa de Control no podrá validarlos escaneando; avisa a la organización.']
