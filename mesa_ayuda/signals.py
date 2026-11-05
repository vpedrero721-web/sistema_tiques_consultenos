import logging

from django.contrib.auth.signals import (
    user_logged_in,
    user_logged_out,
    user_login_failed,
)
from django.db.models.signals import post_migrate
from django.dispatch import receiver
from django.utils import timezone

from .permissions import configurar_grupo_jefe


logger = logging.getLogger("mesa_ayuda.seguridad")


def registrar_evento(request, usuario, accion, tique_id="-"):
    ip = request.META.get("REMOTE_ADDR", "-") if request else "-"
    logger.info(
        "fecha=%s usuario=%s accion=%s tique_id=%s ip=%s",
        timezone.now().isoformat(),
        usuario if usuario is not None else "desconocido",
        accion,
        tique_id if tique_id is not None else "-",
        ip,
    )


@receiver(post_migrate, dispatch_uid="mesa_ayuda_configurar_grupo_jefe")
def crear_grupo_jefe(sender, **kwargs):
    if sender.name == "mesa_ayuda":
        configurar_grupo_jefe()


@receiver(user_logged_in, dispatch_uid="mesa_ayuda_login_exitoso")
def registrar_login_exitoso(sender, request, user, **kwargs):
    registrar_evento(request, user.pk, "login_exitoso")


@receiver(user_login_failed, dispatch_uid="mesa_ayuda_login_fallido")
def registrar_login_fallido(sender, request, **kwargs):
    registrar_evento(request, None, "login_fallido")


@receiver(user_logged_out, dispatch_uid="mesa_ayuda_logout")
def registrar_logout(sender, request, user, **kwargs):
    registrar_evento(request, user.pk if user else None, "logout")
