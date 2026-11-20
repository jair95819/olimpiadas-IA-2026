from django.http import HttpResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe


@require_safe
@never_cache
def salud(request):
    """Responde «ok» sin tocar la base: lo consulta un ping cada pocos minutos para que Render no duerma el servicio."""
    return HttpResponse('ok', content_type='text/plain')
