from django.urls import path

from .views import acceso, capitan, competicion, inhabilitados, mesa, partido

app_name = 'panel'

urlpatterns = [
    # Acceso
    path('', acceso.inicio, name='inicio'),
    path('entrar/', acceso.Entrar.as_view(), name='entrar'),
    path('salir/', acceso.salir, name='salir'),
    path('clave/', acceso.Clave.as_view(), name='clave'),
    # Mesa de Control
    path('mesa/', mesa.mesa, name='mesa'),
    path('mesa/cambios/', mesa.cambios, name='cambios'),
    path('mesa/inhabilitados/', inhabilitados.inhabilitados, name='inhabilitados'),
    path('mesa/inhabilitados/agregar/', inhabilitados.inhabilitacion_agregar, name='inhabilitacion_agregar'),
    path('mesa/inhabilitados/<int:pk>/retirar/', inhabilitados.inhabilitacion_retirar, name='inhabilitacion_retirar'),
    path('mesa/competicion/', competicion.competicion_mesa, name='mesa_competicion'),
    path('mesa/partidos/<int:pk>/', partido.partido, name='partido'),
    path('mesa/partidos/<int:pk>/accion/', partido.accion, name='accion'),
    path('mesa/partidos/<int:pk>/validacion/', partido.validacion, name='validacion'),
    path('mesa/partidos/<int:pk>/marcador/', partido.marcador, name='marcador'),
    path('mesa/partidos/<int:pk>/alineacion/', partido.alineacion, name='alineacion'),
    # Capitán
    path('capitan/', capitan.inicio, name='capitan'),
    path('capitan/jugadores/', capitan.jugadores, name='capitan_jugadores'),
    path('capitan/resultados/', capitan.resultados, name='capitan_resultados'),
    path('capitan/competicion/', competicion.competicion_capitan, name='competicion'),
    path('capitan/competicion/partidos/<int:pk>/', competicion.partido_competicion, name='competicion_partido'),
    path('capitan/partidos/<int:pk>/', capitan.partido, name='capitan_partido'),
    path('capitan/partidos/<int:pk>/cambio/', capitan.cambio, name='capitan_cambio'),
    path('capitan/jugadores/<int:pk>/estado/', capitan.jugador_estado, name='capitan_jugador'),
]
