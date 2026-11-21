from django.conf import settings
from django.db.models import Prefetch
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from torneo.estadisticas import estadisticas
from torneo.models import Alineacion, Disciplina, Equipo, FaseGrupo, Partido
from torneo.posiciones import SinTabla, posiciones

from . import serializers

# Copia de unos segundos de cada respuesta (ver API_CACHE_SEGUNDOS en settings): solo se guardan los GET con 200.
en_cache = method_decorator(cache_page(settings.API_CACHE_SEGUNDOS), name='dispatch')


@en_cache
class LecturaPublica(viewsets.ReadOnlyModelViewSet):
    """Base de los endpoints del Livescore: públicos, sin sesión y solo GET."""

    permission_classes = [AllowAny]
    authentication_classes = []


def filtrar_categoria(qs, request):
    """?disciplina=<id>&genero=<masculino|femenino|mixto> sobre modelos con esos dos campos."""
    params = request.query_params
    if disciplina := params.get('disciplina'):
        qs = qs.filter(disciplina_id=disciplina)
    if genero := params.get('genero'):
        qs = qs.filter(genero=genero)
    return qs


class DisciplinaViewSet(LecturaPublica):
    queryset = Disciplina.objects.all()
    serializer_class = serializers.DisciplinaSerializer


class FaseGrupoViewSet(LecturaPublica):
    serializer_class = serializers.FaseGrupoSerializer

    def get_queryset(self):
        return filtrar_categoria(FaseGrupo.objects.select_related('disciplina'), self.request)

    @action(detail=True, methods=['get'])
    def posiciones(self, request, pk=None):
        try:
            filas = posiciones(self.get_object())
        except SinTabla as e:
            raise NotFound(str(e))
        return Response([{**f, 'equipo': serializers.EquipoSerializer(f['equipo']).data} for f in filas])


class EquipoViewSet(LecturaPublica):
    def get_serializer_class(self):
        return serializers.EquipoDetalleSerializer if self.action == 'retrieve' else serializers.EquipoSerializer

    def get_queryset(self):
        qs = Equipo.objects.select_related('pais', 'ciclo')
        if self.action == 'retrieve':
            qs = qs.prefetch_related('jugadores')
        return filtrar_categoria(qs, self.request)


class PartidoViewSet(LecturaPublica):
    def get_serializer_class(self):
        return serializers.PartidoDetalleSerializer if self.action == 'retrieve' else serializers.PartidoSerializer

    def get_queryset(self):
        qs = Partido.objects.select_related(
            'fase_grupo__disciplina', 'equipo_a__pais', 'equipo_a__ciclo', 'equipo_b__pais', 'equipo_b__ciclo',
        )
        if self.action == 'retrieve':
            qs = qs.prefetch_related(Prefetch('alineacion', queryset=Alineacion.objects.select_related('jugador')))
        params = self.request.query_params
        if disciplina := params.get('disciplina'):
            qs = qs.filter(fase_grupo__disciplina_id=disciplina)
        if genero := params.get('genero'):
            qs = qs.filter(fase_grupo__genero=genero)
        if fase := params.get('fase'):
            qs = qs.filter(fase_grupo_id=fase)
        if estado := params.get('estado'):
            qs = qs.filter(estado=estado)
        return qs


@en_cache
class EstadisticasViewSet(viewsets.ViewSet):
    """Goleadores, asistentes y tarjetas de una categoría (?disciplina=&genero=). Público, de solo lectura."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def list(self, request):
        params = request.query_params
        disciplina, genero = params.get('disciplina'), params.get('genero')
        if disciplina is not None and not disciplina.isdigit():
            raise NotFound('«disciplina» debe ser el id de una disciplina.')
        tablas = estadisticas(disciplina, genero)
        return Response({
            nombre: [
                {
                    'posicion': f['posicion'],
                    'jugador': serializers.JugadorSerializer(f['jugador']).data,  # sin DNI ni código
                    'equipo': serializers.EquipoSerializer(f['equipo']).data,
                    'total': f['total'],
                }
                for f in filas
            ]
            for nombre, filas in tablas.items()
        })
