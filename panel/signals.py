from django.contrib.auth.models import Group
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Capitan
from .roles import GRUPO_CAPITANES


@receiver(post_save, sender=Capitan)
def al_ser_capitan(sender, instance, created, **kwargs):
    """Quien capitanea un equipo entra al grupo Capitanes sin tocar nada más."""
    if created:
        grupo, _ = Group.objects.get_or_create(name=GRUPO_CAPITANES)
        instance.usuario.groups.add(grupo)


@receiver(post_delete, sender=Capitan)
def al_dejar_de_serlo(sender, instance, **kwargs):
    """Sin ningún equipo que capitanear, sale del grupo (el usuario puede estar ya borrado: se ignora)."""
    if not Capitan.objects.filter(usuario_id=instance.usuario_id).exists():
        grupo = Group.objects.filter(name=GRUPO_CAPITANES).first()
        usuario = type(instance.usuario).objects.filter(pk=instance.usuario_id).first()
        if grupo and usuario:
            usuario.groups.remove(grupo)
