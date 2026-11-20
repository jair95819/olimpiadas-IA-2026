from rest_framework import serializers

from torneo.estadisticas import resumen_de_plantel
from torneo.models import Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido


class PaisSerializer(serializers.ModelSerializer):
    class Meta:
        model = Pais
        fields = ['id', 'nombre', 'bandera_url', 'abreviatura']


class CicloSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ciclo
        fields = ['id', 'nombre', 'numero_orden']


class DisciplinaSerializer(serializers.ModelSerializer):
    class Meta:
        model = Disciplina
        fields = ['id', 'nombre', 'tipo']


class FaseGrupoSerializer(serializers.ModelSerializer):
    deporte = serializers.CharField(source='disciplina.tipo', read_only=True)

    class Meta:
        model = FaseGrupo
        fields = ['id', 'disciplina', 'deporte', 'genero', 'nombre', 'tipo']


class JugadorSerializer(serializers.ModelSerializer):
    # Público: nunca exponer dni ni codigo.
    class Meta:
        model = Jugador
        fields = ['id', 'nombre', 'dorsal']


class EquipoSerializer(serializers.ModelSerializer):
    pais = PaisSerializer(read_only=True)
    ciclo = CicloSerializer(read_only=True)

    class Meta:
        model = Equipo
        fields = ['id', 'disciplina', 'genero', 'pais', 'ciclo']


class EquipoDetalleSerializer(EquipoSerializer):
    jugadores = serializers.SerializerMethodField()

    class Meta(EquipoSerializer.Meta):
        fields = EquipoSerializer.Meta.fields + ['jugadores']

    def get_jugadores(self, equipo):
        """El plantel con lo que lleva cada uno: partidos jugados, goles y asistencias (sin DNI ni código)."""
        resumen = resumen_de_plantel(equipo)
        return [{**JugadorSerializer(j).data, **resumen[j.id]} for j in equipo.jugadores.all()]


class PartidoSerializer(serializers.ModelSerializer):
    fase_grupo = FaseGrupoSerializer(read_only=True)
    # null mientras el partido tiene equipos por definir (una final ya programada, por ejemplo).
    equipo_a = EquipoSerializer(read_only=True, allow_null=True)
    equipo_b = EquipoSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Partido
        fields = ['id', 'fase_grupo', 'equipo_a', 'equipo_b', 'ganador', 'fecha_hora', 'sede', 'estado', 'detalle']


class PartidoDetalleSerializer(PartidoSerializer):
    """El partido de la página de detalle: suma la alineación, que en la lista no hace falta."""

    alineacion = serializers.SerializerMethodField()

    class Meta(PartidoSerializer.Meta):
        fields = PartidoSerializer.Meta.fields + ['alineacion']

    def get_alineacion(self, partido):
        """{"A": {"titulares": [...], "suplentes": [...]}, "B": {...}}; los jugadores van sin DNI ni código."""
        lados = {'A': {'titulares': [], 'suplentes': []}, 'B': {'titulares': [], 'suplentes': []}}
        for a in partido.alineacion.all():  # ya viene ordenada: titulares primero, por dorsal
            lado = {partido.equipo_a_id: 'A', partido.equipo_b_id: 'B'}.get(a.jugador.equipo_id)
            if lado:
                lados[lado]['titulares' if a.titular else 'suplentes'].append(JugadorSerializer(a.jugador).data)
        return lados
