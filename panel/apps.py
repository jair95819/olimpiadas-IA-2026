from django.apps import AppConfig


class PanelConfig(AppConfig):
    name = 'panel'
    verbose_name = 'Panel de acceso'

    def ready(self):
        from . import signals  # noqa: F401
