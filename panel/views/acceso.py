"""Entrar, salir, cambiar la clave y a qué pantalla cae cada rol."""

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.views.decorators.http import require_POST

from .. import roles


class Entrar(LoginView):
    template_name = 'panel/entrar.html'
    redirect_authenticated_user = True


class Clave(PasswordChangeView):
    """Cambiar la propia contraseña (Mesa y Capitanes no entran al admin, donde está la de Django)."""

    template_name = 'panel/clave.html'
    success_url = reverse_lazy('panel:inicio')

    def form_valid(self, form):
        messages.success(self.request, 'Contraseña cambiada.')
        return super().form_valid(form)


@require_POST
def salir(request):
    logout(request)
    return redirect('panel:entrar')


def inicio(request):
    """Cada rol cae en su pantalla."""
    if not request.user.is_authenticated:
        return redirect('panel:entrar')
    rol = roles.rol_de(request.user)
    if rol == roles.ADMINISTRADOR:
        return redirect('admin:index')
    if rol == roles.MESA:
        return redirect('panel:mesa')
    if rol == roles.CAPITAN:
        return redirect('panel:capitan')
    return render(request, 'panel/sin_rol.html', status=403)
