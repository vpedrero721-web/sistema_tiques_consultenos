from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.contrib.auth.password_validation import validate_password
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from django.contrib import admin
from django.test import RequestFactory
from django.contrib.auth.hashers import identify_hasher
from django.core.management import call_command
from io import StringIO

from .models import (
    Area,
    Usuario,
    TipoTique,
    Criticidad,
    Tique,
    HistorialTique,
)
from .admin import UsuarioAdmin, TiqueAdmin
from .forms import TiqueForm, CierreTiqueForm
from .permissions import configurar_grupo_jefe


class PruebasSeguridadAdicionales(TestCase):
    def setUp(self):
        self.area = Area.objects.create(nombre="Área ficticia")
        self.tipo = TipoTique.objects.create(nombre="Consulta ficticia")
        self.criticidad = Criticidad.objects.create(nombre="Media ficticia")
        self.clave = "clave-segura-de-prueba"
        self.jefe = Usuario.objects.create_user(
            username="jefe_ficticio",
            password=self.clave,
            tipo_usuario=Usuario.TipoUsuario.JEFE_MESA,
        )
        self.mesa = Usuario.objects.create_user(
            username="mesa_ficticia",
            password=self.clave,
            tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_MESA,
        )
        self.ejecutivo = Usuario.objects.create_user(
            username="area_ficticio",
            password=self.clave,
            tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_AREA,
            area=self.area,
        )

    def crear_tique(self, **cambios):
        datos = {
            "cliente_nombre": "Cliente Ficticio",
            "cliente_rut": "1111111-4",
            "cliente_telefono": "900000000",
            "cliente_correo": "cliente@example.com",
            "tipo": self.tipo,
            "criticidad": self.criticidad,
            "detalle_servicio": "Servicio ficticio",
            "detalle_problema": "Detalle ficticio suficientemente largo.",
            "creado_por": self.mesa,
        }
        datos.update(cambios)
        return Tique.objects.create(**datos)

    def datos_formulario(self, **cambios):
        datos = {
            "cliente_nombre": "Cliente Ficticio",
            "cliente_rut": "1111111-4",
            "cliente_telefono": "+56 9 0000-0000",
            "cliente_correo": "cliente@example.com",
            "tipo": self.tipo.pk,
            "criticidad": self.criticidad.pk,
            "detalle_servicio": "Servicio de prueba",
            "detalle_problema": "Un problema ficticio y suficientemente largo.",
        }
        datos.update(cambios)
        return datos

    def test_formulario_valida_normaliza_y_rechaza_rut_unicode(self):
        form = TiqueForm(data=self.datos_formulario())
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["cliente_rut"], "1111111-4")
        self.assertEqual(form.cleaned_data["cliente_telefono"], "900000000")

        form = TiqueForm(
            data=self.datos_formulario(cliente_rut="1234567²-5")
        )
        self.assertFalse(form.is_valid())
        self.assertIn("cliente_rut", form.errors)

    def test_validacion_rut_acepta_k_minuscula(self):
        from .validaciones import validar_rut

        rut_con_k = next(
            f"{cuerpo}-k"
            for cuerpo in range(1_000_000, 10_000_000)
            if self._digito_verificador(str(cuerpo)) == "K"
        )
        self.assertEqual(validar_rut(rut_con_k), rut_con_k[:-1] + "K")

    @staticmethod
    def _digito_verificador(cuerpo):
        suma = 0
        multiplicador = 2
        for digito in reversed(cuerpo):
            suma += int(digito) * multiplicador
            multiplicador = 2 if multiplicador == 7 else multiplicador + 1
        resultado = 11 - suma % 11
        return "0" if resultado == 11 else "K" if resultado == 10 else str(resultado)

    def test_formulario_aplica_validaciones_de_nombre_y_textos(self):
        for nombre in ("A", "Cliente 1", "Cliente@" + "a" * 150):
            with self.subTest(nombre=nombre[:10]):
                form = TiqueForm(
                    data=self.datos_formulario(cliente_nombre=nombre)
                )
                self.assertFalse(form.is_valid())

        self.assertFalse(
            TiqueForm(
                data=self.datos_formulario(detalle_problema="corto")
            ).is_valid()
        )
        self.assertFalse(
            TiqueForm(
                data=self.datos_formulario(detalle_servicio="corto")
            ).is_valid()
        )
        self.assertTrue(
            TiqueForm(
                data=self.datos_formulario(cliente_nombre="José O’Connor")
            ).is_valid()
        )
        self.assertFalse(
            TiqueForm(
                data=self.datos_formulario(detalle_servicio="x" * 1001)
            ).is_valid()
        )

    def test_formulario_rechaza_telefonos_no_chilenos(self):
        form = TiqueForm(
            data=self.datos_formulario(cliente_telefono="812345678")
        )
        self.assertFalse(form.is_valid())
        self.assertIn("cliente_telefono", form.errors)

    def test_telefono_con_prefijos_chilenos_se_normaliza(self):
        from .validaciones import validar_telefono

        self.assertEqual(validar_telefono("+56 9 0000-0000"), "900000000")
        self.assertEqual(validar_telefono("56-9 0000 0000"), "900000000")

    def test_observacion_cierre_tiene_limites(self):
        self.assertFalse(
            CierreTiqueForm(
                data={
                    "estado": Tique.Estado.RESUELTO,
                    "observacion_cierre": "",
                }
            ).is_valid()
        )
        self.assertFalse(
            CierreTiqueForm(
                data={
                    "estado": Tique.Estado.RESUELTO,
                    "observacion_cierre": "x" * 1001,
                }
            ).is_valid()
        )

    def test_configuracion_de_contrasenas_y_sesion(self):
        self.assertIn("Argon2PasswordHasher", settings.PASSWORD_HASHERS[0])
        self.assertIn("PBKDF2PasswordHasher", settings.PASSWORD_HASHERS[1])
        self.assertEqual(identify_hasher(self.jefe.password).algorithm, "argon2")
        self.assertEqual(settings.SESSION_COOKIE_AGE, 1800)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertTrue(settings.SECURE_CONTENT_TYPE_NOSNIFF)
        validator = next(
            validator
            for validator in settings.AUTH_PASSWORD_VALIDATORS
            if validator["NAME"].endswith("MinimumLengthValidator")
        )
        self.assertEqual(validator["OPTIONS"]["min_length"], 12)
        with self.assertRaises(ValidationError):
            validate_password("corta")

    def test_bloqueo_login_al_sexto_intento_y_reinicio(self):
        url = reverse("login")
        for _ in range(5):
            self.client.post(
                url, {"username": self.mesa.username, "password": "incorrecta"}
            )
        bloqueado = self.client.post(
            url, {"username": self.mesa.username, "password": self.clave}
        )
        self.assertEqual(bloqueado.status_code, 429)

        from axes.utils import reset

        reset(username=self.mesa.username)
        respuesta = self.client.post(
            url, {"username": self.mesa.username, "password": self.clave}
        )
        self.assertEqual(respuesta.status_code, 302)
        self.assertEqual(
            int(self.client.session["_auth_user_id"]), self.mesa.pk
        )

    def test_usuario_aplica_perfil_y_valida_area(self):
        self.assertTrue(self.jefe.is_staff)
        self.assertFalse(self.mesa.is_staff)
        grupo = configurar_grupo_jefe()
        self.assertIn(self.jefe, grupo.user_set.all())
        codigos = set(grupo.permissions.values_list("codename", flat=True))
        self.assertIn("change_usuario", codigos)
        self.assertIn("view_tique", codigos)
        self.assertNotIn("delete_usuario", codigos)
        self.assertNotIn("delete_tique", codigos)

        with self.assertRaises(ValidationError):
            Usuario(
                username="area_sin_asignar",
                tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_AREA,
            ).full_clean()
        with self.assertRaises(ValidationError):
            Usuario(
                username="mesa_con_area",
                tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_MESA,
                area=self.area,
            ).full_clean()

    def test_jefe_admin_puede_crear_area_y_no_eliminar(self):
        self.client.force_login(self.jefe)
        respuesta = self.client.post(
            reverse("admin:mesa_ayuda_area_add"),
            {"nombre": "Área creada por jefe", "descripcion": "", "activo": "on"},
        )
        self.assertEqual(respuesta.status_code, 302)
        area = Area.objects.get(nombre="Área creada por jefe")
        respuesta = self.client.post(
            reverse("admin:mesa_ayuda_area_delete", args=[area.pk])
        )
        self.assertEqual(respuesta.status_code, 403)

    def test_ejecutivo_mesa_no_ingresa_al_admin(self):
        self.client.force_login(self.mesa)
        respuesta = self.client.get("/admin/")
        self.assertNotEqual(respuesta.status_code, 200)

    def test_usuario_admin_impide_escalar_y_oculta_superusuarios(self):
        superusuario = Usuario.objects.create_superuser(
            username="super_ficticio",
            password=self.clave,
        )
        request = RequestFactory().get("/admin/")
        request.user = self.jefe
        admin_usuarios = UsuarioAdmin(Usuario, admin.site)
        self.assertNotIn(
            superusuario,
            admin_usuarios.get_queryset(request),
        )
        readonly = set(admin_usuarios.get_readonly_fields(request))
        self.assertTrue(
            {"is_superuser", "user_permissions", "groups", "is_staff"}
            .issubset(readonly)
        )
        form = admin_usuarios.get_form(request)
        self.assertNotIn(
            Usuario.TipoUsuario.JEFE_MESA,
            [value for value, _ in form.base_fields["tipo_usuario"].choices],
        )

    def test_jefe_ve_contactos_enmascarados_y_ejecutivo_datos_completos(self):
        tique = self.crear_tique(
            area_destino=self.area,
            estado=Tique.Estado.A_RESOLUCION,
        )
        self.client.force_login(self.jefe)
        respuesta = self.client.get(
            reverse("previsualizar_tique", args=[tique.pk])
        )
        self.assertContains(respuesta, tique.rut_enmascarado)
        self.assertContains(respuesta, tique.telefono_enmascarado)
        self.assertContains(respuesta, tique.correo_enmascarado)
        self.assertNotContains(respuesta, tique.cliente_rut)
        self.assertNotContains(respuesta, tique.cliente_telefono)
        self.assertNotContains(respuesta, tique.cliente_correo)

        self.client.force_login(self.mesa)
        respuesta = self.client.get(
            reverse("previsualizar_tique", args=[tique.pk])
        )
        self.assertContains(respuesta, tique.cliente_rut)
        self.assertContains(respuesta, tique.cliente_telefono)
        self.assertContains(respuesta, tique.cliente_correo)

        self.client.force_login(self.ejecutivo)
        respuesta = self.client.get(
            reverse("previsualizar_tique", args=[tique.pk])
        )
        self.assertContains(respuesta, tique.cliente_rut)
        self.assertContains(respuesta, tique.cliente_telefono)
        self.assertContains(respuesta, tique.cliente_correo)

    def test_admin_de_tiques_no_busca_rut_y_muestra_contactos_enmascarados(self):
        tique = self.crear_tique()
        tique.observacion_cierre = "Observación ficticia de prueba."
        tique.save(update_fields=["observacion_cierre"])
        self.assertNotIn("cliente_rut", TiqueAdmin.search_fields)
        self.client.force_login(self.jefe)
        respuesta = self.client.get(reverse("admin:mesa_ayuda_tique_changelist"))
        self.assertContains(respuesta, tique.rut_enmascarado)
        self.assertNotContains(respuesta, tique.cliente_rut)
        self.assertNotContains(respuesta, tique.cliente_telefono)
        self.assertNotContains(respuesta, tique.cliente_correo)

    def test_auditoria_registra_login_logout_y_denegaciones_sin_pii(self):
        tique = self.crear_tique()
        with self.assertLogs("mesa_ayuda.seguridad", level="INFO") as registros:
            self.client.force_login(self.ejecutivo)
            respuesta = self.client.get(
                reverse("previsualizar_tique", args=[tique.pk])
            )
            self.assertEqual(respuesta.status_code, 404)
            self.client.post(reverse("logout"))

        texto = "\n".join(registros.output)
        self.assertIn("login_exitoso", texto)
        self.assertIn("acceso_denegado_404", texto)
        self.assertIn("logout", texto)
        for dato in (
            tique.cliente_rut,
            tique.cliente_telefono,
            tique.cliente_correo,
            tique.observacion_cierre,
        ):
            if dato:
                self.assertNotIn(dato, texto)

    def test_login_fallido_auditable_sin_credenciales(self):
        with self.assertLogs("mesa_ayuda.seguridad", level="INFO") as registros:
            self.client.post(
                reverse("login"),
                {"username": "usuario@example.com", "password": "secreto-ficticio"},
            )
        self.assertIn("login_fallido", "\n".join(registros.output))
        self.assertNotIn("usuario@example.com", "\n".join(registros.output))
        self.assertNotIn("secreto-ficticio", "\n".join(registros.output))

    def test_denegaciones_403_en_crear_derivar_y_cerrar_son_auditables(self):
        tique = self.crear_tique()
        self.client.force_login(self.jefe)
        with self.assertLogs("mesa_ayuda.seguridad", level="INFO") as registros:
            crear = self.client.get(reverse("crear_tique"))
            derivar = self.client.get(
                reverse("derivar_tique", args=[tique.pk])
            )
            cerrar = self.client.get(
                reverse("cerrar_tique", args=[tique.pk])
            )
        self.assertEqual(
            (crear.status_code, derivar.status_code, cerrar.status_code),
            (403, 403, 403),
        )
        texto = "\n".join(registros.output)
        self.assertEqual(texto.count("acceso_denegado_403"), 3)
        self.assertIn(f"tique_id={tique.pk}", texto)

    def test_cierre_no_copia_observacion_al_historial(self):
        tique = self.crear_tique(
            area_destino=self.area,
            estado=Tique.Estado.A_RESOLUCION,
        )
        self.client.force_login(self.ejecutivo)
        texto = "Observación ficticia que no debe duplicarse."
        respuesta = self.client.post(
            reverse("cerrar_tique", args=[tique.pk]),
            {
                "estado": Tique.Estado.RESUELTO,
                "observacion_cierre": texto,
            },
        )
        self.assertEqual(respuesta.status_code, 302)
        tique.refresh_from_db()
        historial = HistorialTique.objects.get(tique=tique, accion="Cierre")
        self.assertEqual(tique.observacion_cierre, texto)
        self.assertEqual(historial.detalle, "Cierre como Resuelto")
        self.assertNotIn(texto, historial.detalle)

    def test_cierre_rechaza_estado_invalido_y_no_permite_doble_cierre(self):
        tique = self.crear_tique(
            area_destino=self.area,
            estado=Tique.Estado.A_RESOLUCION,
        )
        self.client.force_login(self.ejecutivo)
        respuesta = self.client.post(
            reverse("cerrar_tique", args=[tique.pk]),
            {"estado": "INVENTADO", "observacion_cierre": "Texto ficticio"},
        )
        self.assertEqual(respuesta.status_code, 200)
        tique.refresh_from_db()
        self.assertEqual(tique.estado, Tique.Estado.A_RESOLUCION)

        datos = {
            "estado": Tique.Estado.RESUELTO,
            "observacion_cierre": "Cierre ficticio correcto.",
        }
        self.client.post(reverse("cerrar_tique", args=[tique.pk]), datos)
        segunda = self.client.post(
            reverse("cerrar_tique", args=[tique.pk]), datos
        )
        self.assertEqual(segunda.status_code, 302)
        self.assertEqual(
            HistorialTique.objects.filter(tique=tique, accion="Cierre").count(),
            1,
        )

    def test_detalle_xss_se_renderiza_escapado(self):
        detalle = "<script>alert('ficticio')</script>"
        tique = self.crear_tique(detalle_problema=detalle)
        self.client.force_login(self.mesa)
        respuesta = self.client.get(
            reverse("previsualizar_tique", args=[tique.pk])
        )
        self.assertContains(respuesta, "&lt;script&gt;")
        self.assertNotContains(respuesta, detalle)

    def test_usuario_desactivado_no_inicia_y_sesion_existente_caduca(self):
        tique = self.crear_tique(
            creado_por=self.ejecutivo,
            area_destino=self.area,
            estado=Tique.Estado.RESUELTO,
            cerrado_por=self.ejecutivo,
        )
        login = self.client.post(
            reverse("login"),
            {"username": self.ejecutivo.username, "password": self.clave},
        )
        self.assertEqual(login.status_code, 302)
        self.ejecutivo.is_active = False
        self.ejecutivo.save()
        respuesta = self.client.get(reverse("inicio"))
        self.assertEqual(respuesta.status_code, 302)
        otro_cliente = self.client_class()
        login_desactivado = otro_cliente.post(
            reverse("login"),
            {"username": self.ejecutivo.username, "password": self.clave},
        )
        self.assertEqual(login_desactivado.status_code, 200)
        self.assertNotIn("_auth_user_id", otro_cliente.session)
        tique.refresh_from_db()
        self.assertEqual(tique.creado_por, self.ejecutivo)
        self.assertEqual(tique.cerrado_por, self.ejecutivo)

    def test_eliminar_referencias_de_tique_produce_protected_error(self):
        tique = self.crear_tique(
            area_destino=self.area,
            estado=Tique.Estado.A_RESOLUCION,
        )
        for objeto in (self.area, self.tipo, self.criticidad):
            with self.subTest(model=objeto.__class__.__name__):
                with self.assertRaises(ProtectedError):
                    objeto.delete()
        self.assertTrue(Tique.objects.filter(pk=tique.pk).exists())

    def test_comando_demo_crea_datos_ficticios_y_claves_aleatorias(self):
        salida = StringIO()
        call_command("crear_datos_demo", stdout=salida)
        texto = salida.getvalue()
        self.assertIn("Datos demo listos", texto)
        self.assertIn("demo_mesa:", texto)
        self.assertTrue(
            Tique.objects.filter(cliente_correo="cliente@example.com").exists()
        )


class PruebasSeguridadTiques(TestCase):
    """Pruebas de seguridad y funcionamiento del sistema."""

    def setUp(self):
        # ================================================
        # ÁREAS DE PRUEBA
        # ================================================
        self.area_sistemas = Area.objects.create(
            nombre="Sistemas"
        )

        self.area_soporte = Area.objects.create(
            nombre="Soporte técnico"
        )

        # ================================================
        # CATÁLOGOS
        # ================================================
        self.tipo = TipoTique.objects.create(
            nombre="Problema"
        )

        self.criticidad = Criticidad.objects.create(
            nombre="Alta",
            orden=3,
        )

        # ================================================
        # USUARIOS DE PRUEBA
        # ================================================
        self.jefe = Usuario.objects.create_user(
            username="jefe_test",
            password="ClavePrueba_123!",
            tipo_usuario=Usuario.TipoUsuario.JEFE_MESA,
        )

        self.ejecutivo_mesa = Usuario.objects.create_user(
            username="mesa_test",
            password="ClavePrueba_123!",
            tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_MESA,
        )

        self.otro_ejecutivo_mesa = Usuario.objects.create_user(
            username="mesa_otro_test",
            password="ClavePrueba_123!",
            tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_MESA,
        )

        self.ejecutivo_sistemas = Usuario.objects.create_user(
            username="sistemas_test",
            password="ClavePrueba_123!",
            tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_AREA,
            area=self.area_sistemas,
        )

        self.ejecutivo_soporte = Usuario.objects.create_user(
            username="soporte_test",
            password="ClavePrueba_123!",
            tipo_usuario=Usuario.TipoUsuario.EJECUTIVO_AREA,
            area=self.area_soporte,
        )

        # ================================================
        # TIQUES DE PRUEBA
        # ================================================
        self.tique_nuevo = self.crear_tique(
            creado_por=self.ejecutivo_mesa,
        )

        self.tique_resolucion = self.crear_tique(
            creado_por=self.ejecutivo_mesa,
            area_destino=self.area_sistemas,
            estado=Tique.Estado.A_RESOLUCION,
        )

        self.tique_otro_ejecutivo = self.crear_tique(
            creado_por=self.otro_ejecutivo_mesa,
        )

        self.tique_soporte = self.crear_tique(
            creado_por=self.otro_ejecutivo_mesa,
            area_destino=self.area_soporte,
            estado=Tique.Estado.A_RESOLUCION,
        )

    def crear_tique(
        self,
        creado_por,
        area_destino=None,
        estado=Tique.Estado.NUEVO,
    ):
        """Crea un tique de prueba."""

        return Tique.objects.create(
            cliente_nombre="Cliente de prueba",
            cliente_rut="1111111-4",
            cliente_telefono="900000000",
            cliente_correo="cliente@example.com",
            tipo=self.tipo,
            criticidad=self.criticidad,
            detalle_servicio="Soporte de equipo",
            detalle_problema="El equipo no inicia sesión.",
            area_destino=area_destino,
            creado_por=creado_por,
            estado=estado,
        )

    # ====================================================
    # 1. PRUEBAS DE ACCESO Y CREACIÓN
    # ====================================================

    def test_usuario_no_autenticado_debe_iniciar_sesion(self):
        respuesta = self.client.get(
            reverse("crear_tique")
        )

        self.assertEqual(respuesta.status_code, 302)
        self.assertIn("/login/", respuesta.url)

    def test_ejecutivo_crea_tique_asociado_a_su_usuario(self):
        self.client.force_login(self.ejecutivo_mesa)

        respuesta = self.client.post(
            reverse("crear_tique"),
            {
                "cliente_nombre": "Cliente nuevo",
                "cliente_rut": "1111111-4",
                "cliente_telefono": "900000000",
                "cliente_correo": "nuevo@example.com",
                "tipo": self.tipo.pk,
                "criticidad": self.criticidad.pk,
                "detalle_servicio": "Servicio de prueba",
                "detalle_problema": "Problema de prueba",
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        tique = Tique.objects.get(
            cliente_nombre="Cliente nuevo"
        )

        self.assertEqual(
            tique.creado_por,
            self.ejecutivo_mesa,
        )

        self.assertEqual(
            tique.estado,
            Tique.Estado.NUEVO,
        )

        self.assertTrue(
            HistorialTique.objects.filter(
                tique=tique,
                actor=self.ejecutivo_mesa,
                accion="Creación",
            ).exists()
        )

    def test_ejecutivo_no_consulta_tique_de_otro_ejecutivo(self):
        self.client.force_login(self.ejecutivo_mesa)

        respuesta = self.client.get(
            reverse(
                "previsualizar_tique",
                args=[self.tique_otro_ejecutivo.pk],
            )
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_ejecutivo_area_no_puede_crear_tiques(self):
        self.client.force_login(self.ejecutivo_sistemas)

        respuesta = self.client.get(
            reverse("crear_tique")
        )

        self.assertEqual(respuesta.status_code, 403)

    # ====================================================
    # 2. PRUEBAS DE DERIVACIÓN
    # ====================================================

    def test_ejecutivo_deriva_tique_propio(self):
        self.client.force_login(self.ejecutivo_mesa)

        respuesta = self.client.post(
            reverse(
                "derivar_tique",
                args=[self.tique_nuevo.pk],
            ),
            {
                "area_destino": self.area_sistemas.pk,
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        self.tique_nuevo.refresh_from_db()

        self.assertEqual(
            self.tique_nuevo.estado,
            Tique.Estado.A_RESOLUCION,
        )

        self.assertEqual(
            self.tique_nuevo.area_destino,
            self.area_sistemas,
        )

        self.assertTrue(
            HistorialTique.objects.filter(
                tique=self.tique_nuevo,
                accion="Derivación",
            ).exists()
        )

    # ====================================================
    # 3. PRUEBAS DE CIERRE Y PERMISOS POR ÁREA
    # ====================================================

    def test_ejecutivo_mesa_no_puede_cerrar_tiques(self):
        self.client.force_login(self.ejecutivo_mesa)

        respuesta = self.client.post(
            reverse(
                "cerrar_tique",
                args=[self.tique_resolucion.pk],
            ),
            {
                "estado": Tique.Estado.RESUELTO,
                "observacion_cierre": "Prueba no autorizada.",
            },
        )

        self.assertEqual(respuesta.status_code, 403)

    def test_ejecutivo_area_cierra_tique_de_su_area(self):
        self.client.force_login(self.ejecutivo_sistemas)

        respuesta = self.client.post(
            reverse(
                "cerrar_tique",
                args=[self.tique_resolucion.pk],
            ),
            {
                "estado": Tique.Estado.RESUELTO,
                "observacion_cierre": (
                    "Se revisó el equipo y se restableció el acceso."
                ),
            },
        )

        self.assertEqual(respuesta.status_code, 302)

        self.tique_resolucion.refresh_from_db()

        self.assertEqual(
            self.tique_resolucion.estado,
            Tique.Estado.RESUELTO,
        )

        self.assertEqual(
            self.tique_resolucion.cerrado_por,
            self.ejecutivo_sistemas,
        )

        self.assertTrue(
            self.tique_resolucion.fecha_cierre
        )

        self.assertEqual(
            self.tique_resolucion.observacion_cierre,
            "Se revisó el equipo y se restableció el acceso.",
        )

        self.assertTrue(
            HistorialTique.objects.filter(
                tique=self.tique_resolucion,
                actor=self.ejecutivo_sistemas,
                accion="Cierre",
            ).exists()
        )

    def test_ejecutivo_area_no_cierra_tique_de_otra_area(self):
        self.client.force_login(self.ejecutivo_sistemas)

        respuesta = self.client.get(
            reverse(
                "cerrar_tique",
                args=[self.tique_soporte.pk],
            )
        )

        self.assertEqual(respuesta.status_code, 404)

    def test_ejecutivo_area_solo_ve_tiques_de_su_area(self):
        self.client.force_login(self.ejecutivo_sistemas)

        respuesta = self.client.get(
            reverse("inicio")
        )

        self.assertEqual(respuesta.status_code, 200)

        ids_visibles = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertIn(
            self.tique_resolucion.pk,
            ids_visibles,
        )

        self.assertNotIn(
            self.tique_soporte.pk,
            ids_visibles,
        )

    # ====================================================
    # 4. PRUEBAS DE REPORTES
    # ====================================================

    def test_jefe_puede_consultar_reportes(self):
        self.client.force_login(self.jefe)

        respuesta = self.client.get(
            reverse("inicio")
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertIsNotNone(
            respuesta.context["filtro_form"]
        )

    def test_ejecutivo_mesa_no_recibe_filtros_de_jefatura(self):
        self.client.force_login(self.ejecutivo_mesa)

        respuesta = self.client.get(
            reverse("inicio")
        )

        self.assertEqual(respuesta.status_code, 200)

        self.assertIsNone(
            respuesta.context["filtro_form"]
        )

    # ====================================================
    # 5. PRUEBAS DE FILTROS
    # ====================================================

    def test_jefe_filtra_por_fecha(self):
        self.client.force_login(self.jefe)

        # Situamos un tique en una fecha anterior.
        Tique.objects.filter(
            pk=self.tique_otro_ejecutivo.pk
        ).update(
            fecha_creacion=timezone.now() - timedelta(days=2)
        )

        fecha_hoy = timezone.localdate().isoformat()

        respuesta = self.client.get(
            reverse("inicio"),
            {"fecha_creacion": fecha_hoy},
        )

        self.assertEqual(respuesta.status_code, 200)

        ids = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertIn(
            self.tique_nuevo.pk,
            ids,
        )

        self.assertNotIn(
            self.tique_otro_ejecutivo.pk,
            ids,
        )

    def test_jefe_filtra_por_criticidad(self):
        self.client.force_login(self.jefe)

        criticidad_baja = Criticidad.objects.create(
            nombre="Baja",
            orden=1,
        )

        tique_baja = self.crear_tique(
            creado_por=self.ejecutivo_mesa,
        )

        tique_baja.criticidad = criticidad_baja
        tique_baja.save(
            update_fields=["criticidad"]
        )

        respuesta = self.client.get(
            reverse("inicio"),
            {"criticidad": criticidad_baja.pk},
        )

        self.assertEqual(respuesta.status_code, 200)

        ids = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertEqual(
            ids,
            {tique_baja.pk},
        )

    def test_jefe_filtra_por_tipo(self):
        self.client.force_login(self.jefe)

        tipo_consulta = TipoTique.objects.create(
            nombre="Consulta",
        )

        tique_consulta = self.crear_tique(
            creado_por=self.ejecutivo_mesa,
        )

        tique_consulta.tipo = tipo_consulta
        tique_consulta.save(
            update_fields=["tipo"]
        )

        respuesta = self.client.get(
            reverse("inicio"),
            {"tipo": tipo_consulta.pk},
        )

        self.assertEqual(respuesta.status_code, 200)

        ids = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertEqual(
            ids,
            {tique_consulta.pk},
        )

    def test_jefe_filtra_por_ejecutivo_creador(self):
        self.client.force_login(self.jefe)

        respuesta = self.client.get(
            reverse("inicio"),
            {"creado_por": self.otro_ejecutivo_mesa.pk},
        )

        self.assertEqual(respuesta.status_code, 200)

        ids = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertEqual(
            ids,
            {
                self.tique_otro_ejecutivo.pk,
                self.tique_soporte.pk,
            },
        )

    def test_jefe_filtra_por_ejecutivo_que_cerro(self):
        self.client.force_login(self.jefe)

        tique_cerrado = self.crear_tique(
            creado_por=self.ejecutivo_mesa,
            area_destino=self.area_sistemas,
            estado=Tique.Estado.RESUELTO,
        )

        tique_cerrado.cerrado_por = self.ejecutivo_sistemas
        tique_cerrado.fecha_cierre = timezone.now()

        tique_cerrado.save(
            update_fields=[
                "cerrado_por",
                "fecha_cierre",
            ]
        )

        respuesta = self.client.get(
            reverse("inicio"),
            {"cerrado_por": self.ejecutivo_sistemas.pk},
        )

        self.assertEqual(respuesta.status_code, 200)

        ids = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertEqual(
            ids,
            {tique_cerrado.pk},
        )

    def test_jefe_filtra_por_area(self):
        self.client.force_login(self.jefe)

        respuesta = self.client.get(
            reverse("inicio"),
            {"area_destino": self.area_sistemas.pk},
        )

        self.assertEqual(respuesta.status_code, 200)

        ids = set(
            respuesta.context["tiques"].values_list(
                "pk",
                flat=True,
            )
        )

        self.assertEqual(
            ids,
            {self.tique_resolucion.pk},
        )

    # ====================================================
    # 6. VALIDACIÓN DEL RUT
    # ====================================================

    def test_rechaza_rut_con_digito_verificador_invalido(self):
        self.client.force_login(self.ejecutivo_mesa)

        respuesta = self.client.post(
            reverse("crear_tique"),
            {
                "cliente_nombre": "Cliente RUT inválido",
                "cliente_rut": "12345678-0",
                "cliente_telefono": "900000000",
                "cliente_correo": "prueba@example.com",
                "tipo": self.tipo.pk,
                "criticidad": self.criticidad.pk,
                "detalle_servicio": "Servicio de prueba",
                "detalle_problema": "Problema de prueba",
            },
        )

        # El formulario debe volver a mostrarse con el error.
        self.assertEqual(
            respuesta.status_code,
            200,
        )

        # El tique con RUT inválido no debe guardarse.
        self.assertFalse(
            Tique.objects.filter(
                cliente_nombre="Cliente RUT inválido"
            ).exists()
        )

        # El formulario debe mostrar el error del campo RUT.
        self.assertIn(
            "cliente_rut",
            respuesta.context["form"].errors,
        )
        