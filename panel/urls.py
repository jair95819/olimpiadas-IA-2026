from django.urls import path

from . import competicion, views, views_capitan

app_name = 'panel'

urlpatterns = [
    path('', views.inicio, name='inicio'),
    path('entrar/', views.Entrar.as_view(), name='entrar'),
    path('salir/', views.salir, name='salir'),
    path('clave/', views.Clave.as_view(), name='clave'),
    path('mesa/', views.mesa, name='mesa'),
    path('mesa/cambios/', views.cambios, name='cambios'),
    path('mesa/inhabilitados/', views.inhabilitados, name='inhabilitados'),
    path('mesa/inhabilitados/agregar/', views.inhabilitacion_agregar, name='inhabilitacion_agregar'),
    path('mesa/inhabilitados/<int:pk>/retirar/', views.inhabilitacion_retirar, name='inhabilitacion_retirar'),
    path('mesa/competicion/', competicion.competicion_mesa, name='mesa_competicion'),
    path('mesa/partidos/<int:pk>/', views.partido, name='partido'),
    path('mesa/partidos/<int:pk>/accion/', views.accion, name='accion'),
    path('mesa/partidos/<int:pk>/validacion/', views.validacion, name='validacion'),
    path('mesa/partidos/<int:pk>/marcador/', views.marcador, name='marcador'),
    path('mesa/partidos/<int:pk>/alineacion/', views.alineacion, name='alineacion'),
    path('capitan/', views_capitan.inicio, name='capitan'),
    path('capitan/jugadores/', views_capitan.jugadores, name='capitan_jugadores'),
    path('capitan/resultados/', views_capitan.resultados, name='capitan_resultados'),
    path('capitan/competicion/', views_capitan.competicion, name='competicion'),
    path('capitan/competicion/partidos/<int:pk>/', views_capitan.partido_competicion, name='competicion_partido'),
    path('capitan/partidos/<int:pk>/', views_capitan.partido, name='capitan_partido'),
    path('capitan/partidos/<int:pk>/cambio/', views_capitan.cambio, name='capitan_cambio'),
    path('capitan/jugadores/<int:pk>/estado/', views_capitan.jugador_estado, name='capitan_jugador'),
]
