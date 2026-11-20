import os

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand


class Command(BaseCommand):
    help = (
        'Crea el Administrador (superusuario) con ADMIN_USERNAME y ADMIN_PASSWORD si no existe. Si ya existe no lo toca '
        '(ni su contraseña). Sirve donde no hay terminal, como Render gratis: corre en cada arranque.'
    )

    def handle(self, *args, **opciones):
        usuario = os.environ.get('ADMIN_USERNAME', '').strip()
        clave = os.environ.get('ADMIN_PASSWORD', '')
        if not usuario or not clave:
            self.stdout.write('ADMIN_USERNAME y ADMIN_PASSWORD no están definidos: no se crea ningún Administrador.')
            return
        Usuario = get_user_model()
        if Usuario.objects.filter(username=usuario).exists():
            self.stdout.write(f'El Administrador «{usuario}» ya existe: no se toca.')
            return
        Usuario.objects.create_superuser(usuario, email=os.environ.get('ADMIN_EMAIL', ''), password=clave)
        self.stdout.write(self.style.SUCCESS(f'Administrador «{usuario}» creado.'))
