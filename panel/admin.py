from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin

from .models import Capitan

admin.site.site_title = 'Olimpiadas 2026'
admin.site.site_header = 'Olimpiadas 2026'
admin.site.index_title = 'Administración'
admin.site.index_template = 'admin/panel_index.html'  # el inicio también lleva la barra lateral
admin.site.enable_nav_sidebar = True  # solo abre el hueco: la barra lateral es propia (bloque `nav-sidebar` de admin/base_site.html)


class CapitanInline(admin.TabularInline):
    model = Capitan
    extra = 0
    autocomplete_fields = ('equipo',)
    verbose_name = 'equipo que capitanea'
    verbose_name_plural = 'equipos que capitanea'


@admin.register(Capitan)
class CapitanAdmin(admin.ModelAdmin):
    list_display = ('usuario', 'equipo')
    list_filter = ('equipo__disciplina', 'equipo__genero')
    search_fields = ('usuario__username', 'equipo__pais__nombre')
    autocomplete_fields = ('equipo',)
    list_select_related = ('usuario', 'equipo__pais', 'equipo__disciplina', 'equipo__ciclo')


Usuario = get_user_model()
admin.site.unregister(Usuario)


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    """El usuario del admin de Django, con los equipos que capitanea. Los roles se dan por grupo:
    «Mesa de Control» y «Capitanes» (este se pone solo al asignar un equipo); Administrador es superusuario."""

    inlines = [CapitanInline]
    list_display = ('username', 'first_name', 'last_name', 'is_superuser', 'grupos')
    list_filter = ('is_superuser', 'groups')

    @admin.display(description='Roles')
    def grupos(self, obj):
        return ', '.join(g.name for g in obj.groups.all()) or '—'

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('groups')
