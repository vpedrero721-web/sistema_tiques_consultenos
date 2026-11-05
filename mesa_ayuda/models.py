
# Create your models here.
from django.contrib.auth.models import AbstractUser, UserManager
from django.core.exceptions import ValidationError
from django.db import models


class UsuarioManager(UserManager):
    """Crea los superusuarios con perfil de jefe de mesa."""

    def create_superuser(self, username, email=None, password=None,
                         **extra_fields):
        extra_fields.setdefault("tipo_usuario", "JEFE_MESA")

        return super().create_superuser(
            username,
            email=email,
            password=password,
            **extra_fields,
        )


class Area(models.Model):
    nombre = models.CharField(max_length=100, unique=True)
    descripcion = models.TextField(blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Área"
        verbose_name_plural = "Áreas"

    def __str__(self):
        return self.nombre


class Usuario(AbstractUser):
    """Usuario con un único perfil dentro del sistema."""

    class TipoUsuario(models.TextChoices):
        JEFE_MESA = "JEFE_MESA", "Jefe de mesa"
        EJECUTIVO_MESA = "EJECUTIVO_MESA", "Ejecutivo de mesa"
        EJECUTIVO_AREA = "EJECUTIVO_AREA", "Ejecutivo de área"

    tipo_usuario = models.CharField(
        max_length=25,
        choices=TipoUsuario.choices,
        default=TipoUsuario.EJECUTIVO_MESA,
        verbose_name="Perfil",
    )

    area = models.ForeignKey(
        Area,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="usuarios",
        verbose_name="Área asignada",
    )

    objects = UsuarioManager()

    def clean(self):
        super().clean()
        if self.tipo_usuario == self.TipoUsuario.EJECUTIVO_AREA and not self.area_id:
            raise ValidationError({"area": "El ejecutivo de área debe tener un área asignada."})
        if self.tipo_usuario != self.TipoUsuario.EJECUTIVO_AREA and self.area_id:
            raise ValidationError({"area": "Solo los ejecutivos de área pueden tener un área asignada."})

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if not self.is_superuser:
            self.is_staff = self.tipo_usuario == self.TipoUsuario.JEFE_MESA
            if update_fields is not None:
                kwargs["update_fields"] = set(update_fields) | {"is_staff"}

        super().save(*args, **kwargs)

        from .permissions import configurar_grupo_jefe

        if self.tipo_usuario == self.TipoUsuario.JEFE_MESA:
            configurar_grupo_jefe().user_set.add(self)
        else:
            from django.contrib.auth.models import Group

            group = Group.objects.filter(name="Jefe de mesa").first()
            if group:
                group.user_set.remove(self)

    def __str__(self):
        return f"{self.username} - {self.get_tipo_usuario_display()}"


class TipoTique(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]
        verbose_name = "Tipo de tique"
        verbose_name_plural = "Tipos de tique"

    def __str__(self):
        return self.nombre


class Criticidad(models.Model):
    nombre = models.CharField(max_length=50, unique=True)
    orden = models.PositiveSmallIntegerField(default=1)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["orden", "nombre"]
        verbose_name = "Criticidad"
        verbose_name_plural = "Criticidades"

    def __str__(self):
        return self.nombre


class Tique(models.Model):
    """Registra el requerimiento de un cliente."""

    class Estado(models.TextChoices):
        NUEVO = "NUEVO", "Nuevo"
        A_RESOLUCION = "A_RESOLUCION", "A resolución"
        RESUELTO = "RESUELTO", "Resuelto"
        NO_APLICABLE = "NO_APLICABLE", "No aplicable"

    # Datos del cliente
    cliente_nombre = models.CharField(max_length=150)
    cliente_rut = models.CharField(max_length=12)
    cliente_telefono = models.CharField(max_length=25)
    cliente_correo = models.EmailField()

    # Clasificación del requerimiento
    tipo = models.ForeignKey(
        TipoTique,
        on_delete=models.PROTECT,
        related_name="tiques",
    )
    criticidad = models.ForeignKey(
        Criticidad,
        on_delete=models.PROTECT,
        related_name="tiques",
    )

    # Información del problema
    detalle_servicio = models.TextField()
    detalle_problema = models.TextField()

    # Área responsable de resolverlo
    area_destino = models.ForeignKey(
        Area,
        on_delete=models.PROTECT,
        related_name="tiques",
        null=True,
        blank=True,
    )

    # Usuarios responsables
    creado_por = models.ForeignKey(
        "mesa_ayuda.Usuario",
        on_delete=models.PROTECT,
        related_name="tiques_creados",
    )

    cerrado_por = models.ForeignKey(
        "mesa_ayuda.Usuario",
        on_delete=models.PROTECT,
        related_name="tiques_cerrados",
        null=True,
        blank=True,
    )

    # Estado y observaciones
    estado = models.CharField(
        max_length=20,
        choices=Estado.choices,
        default=Estado.NUEVO,
    )

    observacion_cierre = models.TextField(blank=True)

    # Fechas de seguimiento
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_derivacion = models.DateTimeField(null=True, blank=True)
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-fecha_creacion"]
        verbose_name = "Tique"
        verbose_name_plural = "Tiques"

    @property
    def folio(self):
        if self.pk:
            return f"CON-{self.pk:06d}"
        return "Sin folio"

    @property
    def rut_enmascarado(self):
        cuerpo, separador, dv = self.cliente_rut.rpartition("-")
        if not separador:
            cuerpo, dv = self.cliente_rut[:-1], self.cliente_rut[-1:]
        visible = cuerpo[-3:]
        return f"{'*' * max(len(cuerpo) - len(visible), 0)}{visible}-{dv}"

    @property
    def telefono_enmascarado(self):
        return f"{'*' * max(len(self.cliente_telefono) - 3, 0)}{self.cliente_telefono[-3:]}"

    @property
    def correo_enmascarado(self):
        local, separador, dominio = self.cliente_correo.partition("@")
        if not separador:
            return "***"
        return f"{local[:1]}***@{dominio}"

    def __str__(self):
        return f"{self.folio} - {self.cliente_nombre}"


class HistorialTique(models.Model):
    """Conserva las acciones realizadas sobre cada tique."""

    tique = models.ForeignKey(
        Tique,
        on_delete=models.PROTECT,
        related_name="historial",
    )

    actor = models.ForeignKey(
        "mesa_ayuda.Usuario",
        on_delete=models.PROTECT,
        related_name="acciones_tiques",
    )

    accion = models.CharField(max_length=80)
    detalle = models.TextField(blank=True)

    estado_anterior = models.CharField(
        max_length=20,
        choices=Tique.Estado.choices,
        blank=True,
    )

    estado_nuevo = models.CharField(
        max_length=20,
        choices=Tique.Estado.choices,
        blank=True,
    )

    fecha = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha"]
        verbose_name = "Historial del tique"
        verbose_name_plural = "Historial de tiques"

    def __str__(self):
        return f"{self.tique.folio} - {self.accion}"