import json

from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html

from .alineacion import AlineacionForm
from .marcador import Marcador
from .models import Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido


@admin.register(Pais)
class PaisAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'bandera_url')
    search_fields = ('nombre',)


@admin.register(Ciclo)
class CicloAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'numero_orden')


@admin.register(Disciplina)
class DisciplinaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo')
    list_filter = ('tipo',)


class JugadorInline(admin.TabularInline):
    model = Jugador
    fields = ('nombre', 'dorsal', 'dni', 'codigo')  # el ciclo se toma del equipo
    extra = 0


@admin.register(Equipo)
class EquipoAdmin(admin.ModelAdmin):
    list_display = ('pais', 'ciclo', 'disciplina', 'genero')
    list_filter = ('disciplina', 'genero', 'ciclo')
    search_fields = ('pais__nombre',)
    inlines = [JugadorInline]


@admin.register(Jugador)
class JugadorAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'dorsal', 'equipo', 'ciclo', 'dni', 'codigo')
    list_filter = ('equipo__disciplina', 'equipo__genero', 'ciclo')
    search_fields = ('nombre', 'dni', 'codigo')
    autocomplete_fields = ('equipo',)
    readonly_fields = ('ciclo',)  # se copia del equipo al guardar
    list_select_related = ('equipo__pais', 'equipo__disciplina', 'ciclo')


@admin.register(FaseGrupo)
class FaseGrupoAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo', 'disciplina', 'genero')
    list_filter = ('disciplina', 'genero', 'tipo')


@admin.register(Partido)
class PartidoAdmin(admin.ModelAdmin):
    fields = ('fase_grupo', 'equipo_a', 'equipo_b', 'fecha_hora', 'sede', 'estado', 'ganador', 'alineacion', 'marcador', 'detalle_json')
    readonly_fields = ('ganador', 'alineacion', 'marcador', 'detalle_json')  # se editan en sus propias pantallas
    list_display = ('__str__', 'fecha_hora', 'sede', 'estado', 'ganador', 'marcador')
    list_filter = ('estado', 'fase_grupo__disciplina', 'fase_grupo__genero', 'fase_grupo')
    date_hierarchy = 'fecha_hora'
    list_select_related = ('fase_grupo__disciplina', 'equipo_a__pais', 'equipo_b__pais', 'ganador__pais')

    @admin.display(description='Marcador')
    def marcador(self, obj):
        if not obj or not obj.pk:
            return '— (guarda el partido primero)'
        if not obj.tiene_equipos:
            return '— (define los dos equipos primero)'
        return format_html('<a href="{}">Registrar marcador</a>', reverse('admin:torneo_partido_marcador', args=[obj.pk]))

    @admin.display(description='Alineación')
    def alineacion(self, obj):
        if not obj or not obj.pk:
            return '— (guarda el partido primero)'
        if not obj.tiene_equipos:
            return '— (define los dos equipos primero)'
        return format_html('<a href="{}">Registrar alineación</a>', reverse('admin:torneo_partido_alineacion', args=[obj.pk]))

    @admin.display(description='Detalle (JSON)')
    def detalle_json(self, obj):
        if not obj or not obj.pk:
            return '—'
        return format_html('<pre>{}</pre>', json.dumps(obj.detalle, ensure_ascii=False, indent=2))

    def get_urls(self):
        propias = [
            path(
                '<path:object_id>/marcador/',
                self.admin_site.admin_view(self.marcador_view),
                name='torneo_partido_marcador',
            ),
            path(
                '<path:object_id>/alineacion/',
                self.admin_site.admin_view(self.alineacion_view),
                name='torneo_partido_alineacion',
            ),
        ]
        return propias + super().get_urls()

    def _partido_a_editar(self, request, object_id):
        partido = get_object_or_404(
            Partido.objects.select_related('fase_grupo__disciplina', 'equipo_a__pais', 'equipo_a__ciclo', 'equipo_b__pais', 'equipo_b__ciclo'),
            pk=object_id,
        )
        if not self.has_change_permission(request, partido):
            raise PermissionDenied
        return partido

    def _sin_equipos(self, request, partido):
        """Marcador y alineación necesitan a los dos equipos: si faltan, vuelve a la ficha con el aviso."""
        if partido.tiene_equipos:
            return None
        messages.error(request, 'Define los dos equipos del partido antes de registrar marcador o alineación.')
        return redirect('admin:torneo_partido_change', partido.pk)

    def _pantalla(self, request, partido, plantilla, titulo, **extra):
        contexto = {
            **self.admin_site.each_context(request),
            'opts': self.opts,
            'original': partido,
            'title': f'{titulo} · {partido}',
            **extra,
        }
        return TemplateResponse(request, f'admin/torneo/partido/{plantilla}.html', contexto)

    def marcador_view(self, request, object_id):
        partido = self._partido_a_editar(request, object_id)
        if volver := self._sin_equipos(request, partido):
            return volver
        marcador = Marcador(partido, request.POST or None)
        if request.method == 'POST' and marcador.guardar():
            messages.success(request, 'Marcador guardado.')
            return redirect(request.path)
        return self._pantalla(request, partido, 'marcador', 'Marcador', marcador=marcador)

    def alineacion_view(self, request, object_id):
        partido = self._partido_a_editar(request, object_id)
        if volver := self._sin_equipos(request, partido):
            return volver
        alineacion = AlineacionForm(partido, request.POST or None)
        if request.method == 'POST' and alineacion.guardar():
            messages.success(request, 'Alineación guardada.')
            return redirect(request.path)
        return self._pantalla(request, partido, 'alineacion', 'Alineación', alineacion=alineacion)
