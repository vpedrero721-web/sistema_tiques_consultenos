from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import (
    Area,
    Usuario,
    TipoTique,
    Criticidad,
    Tique,
    HistorialTique,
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
            cliente_rut="12345678-5",
            cliente_telefono="912345678",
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
                "cliente_rut": "12345678-5",
                "cliente_telefono": "912345678",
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
                "cliente_telefono": "912345678",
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
        