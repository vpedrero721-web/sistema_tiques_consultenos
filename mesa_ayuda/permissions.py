from django.apps import apps
from django.contrib.auth.models import Group, Permission
from django.contrib.contenttypes.models import ContentType


PERMISOS_JEFE = {
    "Usuario": ("view", "add", "change"),
    "Area": ("view", "add", "change"),
    "TipoTique": ("view", "add", "change"),
    "Criticidad": ("view", "add", "change"),
    "Tique": ("view",),
    "HistorialTique": ("view",),
}


def configurar_grupo_jefe():
    grupo, _ = Group.objects.get_or_create(name="Jefe de mesa")
    permisos = []
    for nombre_modelo, acciones in PERMISOS_JEFE.items():
        modelo = apps.get_model("mesa_ayuda", nombre_modelo)
        tipo_contenido = ContentType.objects.get_for_model(modelo)
        permisos.extend(
            Permission.objects.filter(
                content_type=tipo_contenido,
                codename__in=[
                    f"{accion}_{modelo._meta.model_name}"
                    for accion in acciones
                ],
            )
        )
    grupo.permissions.set(permisos)
    return grupo
