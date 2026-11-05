from django.apps import AppConfig


class MesaAyudaConfig(AppConfig):
    name = 'mesa_ayuda'

    def ready(self):
        from . import signals
