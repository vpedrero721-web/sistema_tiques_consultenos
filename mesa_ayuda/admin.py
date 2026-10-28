from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import (
    Usuario,
    Area,
    TipoTique,
    Criticidad,
    Tique,
    HistorialTique,
)


# =========================================================
# USUARIOS
# Las cuentas se desactivan, no se eliminan.
# =========================================================

@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):

    fieldsets = UserAdmin.fieldsets + (
        ("Datos de Consúltenos", {
            "fields": ("tipo_usuario", "area"),
        }),
    )

    add_fieldsets = UserAdmin.add_fieldsets + (
        ("Datos de Consúltenos", {
            "fields": ("tipo_usuario", "area"),
        }),
    )

    list_display = (
        "username",
        "first_name",
        "last_name",
        "email",
        "tipo_usuario",
        "area",
        "is_active",
    )

    list_editable = ("is_active",)

    list_filter = (
        "tipo_usuario",
        "area",
        "is_active",
    )

    search_fields = (
        "username",
        "first_name",
        "last_name",
        "email",
    )

    ordering = ("username",)

    def has_delete_permission(self, request, obj=None):
        # Nunca se eliminan cuentas desde este panel.
        return False


# =========================================================
# ÁREAS
# No se eliminan áreas que tengan tiques asociados.
# =========================================================

@admin.register(Area)
class AreaAdmin(admin.ModelAdmin):

    list_display = (
        "nombre",
        "descripcion",
        "activo",
    )

    list_editable = ("activo",)
    search_fields = ("nombre",)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.tiques.exists():
            return False

        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


# =========================================================
# TIPOS DE TIQUE
# No se eliminan tipos que tengan tiques asociados.
# =========================================================

@admin.register(TipoTique)
class TipoTiqueAdmin(admin.ModelAdmin):

    list_display = (
        "nombre",
        "activo",
    )

    list_editable = ("activo",)
    search_fields = ("nombre",)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.tiques.exists():
            return False

        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


# =========================================================
# CRITICIDADES
# No se eliminan criticidades utilizadas por tiques.
# =========================================================

@admin.register(Criticidad)
class CriticidadAdmin(admin.ModelAdmin):

    list_display = (
        "nombre",
        "orden",
        "activo",
    )

    list_editable = (
        "orden",
        "activo",
    )

    search_fields = ("nombre",)

    def has_delete_permission(self, request, obj=None):
        if obj is not None and obj.tiques.exists():
            return False

        return super().has_delete_permission(request, obj)

    def get_actions(self, request):
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions


# =========================================================
# TIQUES
# Se consultan desde el administrador, sin editarlos aquí.
# Los cambios de estado deben pasar por el flujo del sistema.
# =========================================================

@admin.register(Tique)
class TiqueAdmin(admin.ModelAdmin):

    list_display = (
        "folio",
        "cliente_nombre",
        "tipo",
        "criticidad",
        "area_destino",
        "estado",
        "creado_por",
        "fecha_creacion",
        "cerrado_por",
    )

    list_filter = (
        "estado",
        "tipo",
        "criticidad",
        "area_destino",
        "fecha_creacion",
    )

    search_fields = (
        "cliente_nombre",
        "cliente_rut",
        "creado_por__username",
        "cerrado_por__username",
    )

    readonly_fields = (
        "folio",
        "cliente_nombre",
        "cliente_rut",
        "cliente_telefono",
        "cliente_correo",
        "tipo",
        "criticidad",
        "detalle_servicio",
        "detalle_problema",
        "area_destino",
        "creado_por",
        "cerrado_por",
        "estado",
        "observacion_cierre",
        "fecha_creacion",
        "fecha_derivacion",
        "fecha_cierre",
        "fecha_actualizacion",
    )

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


# =========================================================
# HISTORIAL
# Registro de consulta: no se permite modificar ni eliminar.
# =========================================================

@admin.register(HistorialTique)
class HistorialTiqueAdmin(admin.ModelAdmin):

    list_display = (
        "tique",
        "actor",
        "accion",
        "estado_anterior",
        "estado_nuevo",
        "fecha",
    )

    list_filter = (
        "accion",
        "fecha",
    )

    search_fields = (
        "tique__cliente_nombre",
        "actor__username",
    )

    readonly_fields = (
        "tique",
        "actor",
        "accion",
        "detalle",
        "estado_anterior",
        "estado_nuevo",
        "fecha",
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
    