import json

from django.contrib import admin
from django.db.models import Q
from django.urls import reverse
from django.utils.html import format_html

from .models import CambioEnviado, Ciclo, Disciplina, Equipo, FaseGrupo, Jugador, Pais, Partido, VerificacionAlineacion


@admin.register(Pais)
class PaisAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'abreviatura', 'bandera_url')
    list_display_links = ('nombre',)
    list_editable = ('abreviatura',)  # se llena de corrido desde la lista
    search_fields = ('nombre', 'abreviatura')


@admin.register(Ciclo)
class CicloAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'numero_orden')


@admin.register(Disciplina)
class DisciplinaAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'tipo')
    list_filter = ('tipo',)


class JugadorInline(admin.TabularInline):
    model = Jugador
    fields = ('nombre', 'dorsal', 'dni', 'codigo', 'habilitado')  # el ciclo se toma del equipo
    extra = 0


@admin.register(Equipo)
class EquipoAdmin(admin.ModelAdmin):
    list_display = ('pais', 'ciclo', 'disciplina', 'genero')
    list_filter = ('disciplina', 'genero', 'ciclo')
    search_fields = ('pais__nombre',)
    inlines = [JugadorInline]


class IdentificacionFilter(admin.SimpleListFilter):
    """Los jugadores sin DNI ni código no se pueden validar escaneando en la Mesa de Control."""

    title = 'identificación'
    parameter_name = 'identificacion'

    def lookups(self, request, model_admin):
        return [('sin', 'Sin DNI ni código'), ('con', 'Con DNI o código')]

    def queryset(self, request, queryset):
        sin = Q(dni__isnull=True) & Q(codigo__isnull=True)
        if self.value() == 'sin':
            return queryset.filter(sin)
        if self.value() == 'con':
            return queryset.exclude(sin)
        return queryset


@admin.register(Jugador)
class JugadorAdmin(admin.ModelAdmin):
    list_display = ('nombre', 'dorsal', 'equipo', 'ciclo', 'habilitado', 'inhabilitado_por_mesa', 'dni', 'codigo')
    list_filter = ('habilitado', 'inhabilitado_por_mesa', IdentificacionFilter, 'equipo__disciplina', 'equipo__genero', 'ciclo')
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
        return format_html('<a href="{}">Registrar marcador</a>', reverse('panel:marcador', args=[obj.pk]))

    @admin.display(description='Alineación')
    def alineacion(self, obj):
        if not obj or not obj.pk:
            return '— (guarda el partido primero)'
        if not obj.tiene_equipos:
            return '— (define los dos equipos primero)'
        return format_html('<a href="{}">Registrar alineación</a>', reverse('panel:alineacion', args=[obj.pk]))

    @admin.display(description='Detalle (JSON)')
    def detalle_json(self, obj):
        if not obj or not obj.pk:
            return '—'
        return format_html('<pre>{}</pre>', json.dumps(obj.detalle, ensure_ascii=False, indent=2))


@admin.register(VerificacionAlineacion)
class VerificacionAlineacionAdmin(admin.ModelAdmin):
    """Para ver quién verificó qué y quitar una verificación si hace falta (la Mesa lo hace desde su panel)."""

    list_display = ('partido', 'equipo', 'verificada_por', 'verificada_en')
    list_filter = ('equipo__disciplina', 'equipo__genero')
    list_select_related = ('partido__fase_grupo', 'partido__equipo_a__pais', 'partido__equipo_b__pais', 'equipo__pais', 'verificada_por')


@admin.register(CambioEnviado)
class CambioEnviadoAdmin(admin.ModelAdmin):
    """Los cambios que enviaron los capitanes; la Mesa los registra o descarta desde su panel."""

    list_display = ('equipo', 'sale', 'entra', 'partido', 'estado', 'enviado_en')
    list_filter = ('estado', 'equipo__disciplina', 'equipo__genero')
    list_select_related = ('partido__fase_grupo', 'equipo__pais', 'sale', 'entra')
