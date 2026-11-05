from django.contrib.auth import get_user_model
from django.core.management import BaseCommand
from django.utils.crypto import get_random_string

from mesa_ayuda.models import Area, Criticidad, Tique, TipoTique


class Command(BaseCommand):
    help = "Crea datos ficticios para probar Consúltenos."

    def handle(self, *args, **options):
        usuario_modelo = get_user_model()
        area, _ = Area.objects.get_or_create(
            nombre="Área de ejemplo",
            defaults={"descripcion": "Datos ficticios de demostración"},
        )
        tipo, _ = TipoTique.objects.get_or_create(nombre="Consulta demo")
        criticidad, _ = Criticidad.objects.get_or_create(
            nombre="Media demo",
            defaults={"orden": 2},
        )

        usuarios = (
            ("demo_jefe", "JEFE_MESA", None),
            ("demo_mesa", "EJECUTIVO_MESA", None),
            ("demo_area", "EJECUTIVO_AREA", area),
        )
        creador = None
        for username, perfil, area_usuario in usuarios:
            usuario, creado = usuario_modelo.objects.get_or_create(
                username=username,
                defaults={
                    "tipo_usuario": perfil,
                    "area": area_usuario,
                    "email": f"{username}@example.com",
                },
            )
            if creado:
                password = get_random_string(24)
                usuario.set_password(password)
                usuario.save()
                self.stdout.write(f"{username}: {password}")
            else:
                self.stdout.write(f"{username}: ya existente; sin cambio de clave")
            if username == "demo_mesa":
                creador = usuario

        if creador is None:
            raise RuntimeError("No fue posible obtener el usuario demo_mesa.")

        Tique.objects.get_or_create(
            cliente_rut="1111111-4",
            defaults={
                "cliente_nombre": "Cliente Ficticio",
                "cliente_telefono": "900000000",
                "cliente_correo": "cliente@example.com",
                "tipo": tipo,
                "criticidad": criticidad,
                "detalle_servicio": "Servicio ficticio de demostración",
                "detalle_problema": "Este es un problema ficticio de prueba.",
                "area_destino": area,
                "creado_por": creador,
                "estado": Tique.Estado.A_RESOLUCION,
            },
        )
        self.stdout.write(self.style.SUCCESS("Datos demo listos."))
