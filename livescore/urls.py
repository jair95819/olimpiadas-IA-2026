from rest_framework.routers import DefaultRouter

from . import views

router = DefaultRouter()
router.register('disciplinas', views.DisciplinaViewSet, basename='disciplina')
router.register('fases', views.FaseGrupoViewSet, basename='fase')
router.register('equipos', views.EquipoViewSet, basename='equipo')
router.register('partidos', views.PartidoViewSet, basename='partido')
router.register('estadisticas', views.EstadisticasViewSet, basename='estadistica')

urlpatterns = router.urls
