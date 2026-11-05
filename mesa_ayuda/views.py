from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import Http404
from django.shortcuts import render, redirect
from django.utils import timezone

from .forms import (
    TiqueForm,
    DerivarTiqueForm,
    CierreTiqueForm,
    ReporteTiqueForm,
)

from .models import Tique, HistorialTique, Usuario
from .signals import registrar_evento


def obtener_tique_autorizado(request, pk):
    """Devuelve únicamente tiques accesibles para el usuario."""

    tiques = Tique.objects.select_related(
        "tipo",
        "criticidad",
        "area_destino",
        "creado_por",
        "cerrado_por",
    )

    if request.user.tipo_usuario == Usuario.TipoUsuario.JEFE_MESA:
        tique = tiques.filter(pk=pk).first()
        if tique:
            return tique
        registrar_evento(request, request.user.pk, "acceso_denegado_404", pk)
        raise Http404("Tique no encontrado.")

    if request.user.tipo_usuario == Usuario.TipoUsuario.EJECUTIVO_MESA:
        tique = tiques.filter(pk=pk, creado_por=request.user).first()
        if tique:
            return tique
        registrar_evento(request, request.user.pk, "acceso_denegado_404", pk)
        raise Http404("Tique no encontrado.")

    if (
        request.user.tipo_usuario == Usuario.TipoUsuario.EJECUTIVO_AREA
        and request.user.area_id
    ):
        tique = tiques.filter(
            pk=pk,
            area_destino_id=request.user.area_id,
        ).first()
        if tique:
            return tique
        registrar_evento(request, request.user.pk, "acceso_denegado_404", pk)
        raise Http404("Tique no encontrado.")

    registrar_evento(request, request.user.pk, "acceso_denegado_404", pk)
    raise Http404("Tique no encontrado.")


@login_required
def inicio(request):
    """Muestra los tiques autorizados y permite filtrarlos al jefe."""

    usuario = request.user

    tiques = Tique.objects.select_related(
        "tipo",
        "criticidad",
        "area_destino",
        "creado_por",
        "cerrado_por",
    )

    filtro_form = None

    if usuario.tipo_usuario == Usuario.TipoUsuario.JEFE_MESA:
        filtro_form = ReporteTiqueForm(request.GET)

        if filtro_form.is_valid():
            datos = filtro_form.cleaned_data

            if datos["fecha_creacion"]:
                tiques = tiques.filter(
                    fecha_creacion__date=datos["fecha_creacion"]
                )

            if datos["criticidad"]:
                tiques = tiques.filter(
                    criticidad=datos["criticidad"]
                )

            if datos["tipo"]:
                tiques = tiques.filter(
                    tipo=datos["tipo"]
                )

            if datos["creado_por"]:
                tiques = tiques.filter(
                    creado_por=datos["creado_por"]
                )

            if datos["cerrado_por"]:
                tiques = tiques.filter(
                    cerrado_por=datos["cerrado_por"]
                )

            if datos["area_destino"]:
                tiques = tiques.filter(
                    area_destino=datos["area_destino"]
                )

    elif usuario.tipo_usuario == Usuario.TipoUsuario.EJECUTIVO_MESA:
        tiques = tiques.filter(creado_por=usuario)

    elif (
        usuario.tipo_usuario == Usuario.TipoUsuario.EJECUTIVO_AREA
        and usuario.area_id
    ):
        tiques = tiques.filter(
            area_destino_id=usuario.area_id
        )

    else:
        tiques = tiques.none()

    return render(
        request,
        "mesa_ayuda/inicio.html",
        {
            "tiques": tiques,
            "filtro_form": filtro_form,
        },
    )

@login_required
def crear_tique(request):
    """Registra un tique a nombre del ejecutivo autenticado."""

    if (
        request.user.tipo_usuario
        != Usuario.TipoUsuario.EJECUTIVO_MESA
    ):
        registrar_evento(
            request, request.user.pk, "acceso_denegado_403"
        )
        raise PermissionDenied(
            "Este perfil no puede crear tiques."
        )

    if request.method == "POST":
        form = TiqueForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                tique = form.save(commit=False)
                tique.creado_por = request.user
                tique.save()

                HistorialTique.objects.create(
                    tique=tique,
                    actor=request.user,
                    accion="Creación",
                    detalle="Tique registrado en la mesa de ayuda.",
                    estado_anterior="",
                    estado_nuevo=tique.estado,
                )

            messages.success(
                request,
                f"El tique {tique.folio} fue creado correctamente.",
            )
            return redirect("previsualizar_tique", pk=tique.pk)

    else:
        form = TiqueForm()

    return render(
        request,
        "mesa_ayuda/crear_tique.html",
        {"form": form},
    )


@login_required
def previsualizar_tique(request, pk):
    """Muestra el resumen de un tique autorizado."""

    tique = obtener_tique_autorizado(request, pk)

    return render(
        request,
        "mesa_ayuda/previsualizar_tique.html",
        {"tique": tique},
    )


@login_required
def derivar_tique(request, pk):
    """Deriva un tique propio a un área responsable."""

    if (
        request.user.tipo_usuario
        != Usuario.TipoUsuario.EJECUTIVO_MESA
    ):
        registrar_evento(
            request, request.user.pk, "acceso_denegado_403", pk
        )
        raise PermissionDenied(
            "Solo un ejecutivo de mesa puede derivar tiques."
        )

    tique = Tique.objects.filter(
        pk=pk,
        creado_por=request.user,
    ).first()
    if not tique:
        registrar_evento(
            request, request.user.pk, "acceso_denegado_404", pk
        )
        raise Http404("Tique no encontrado.")

    if tique.estado != Tique.Estado.NUEVO:
        messages.error(
            request,
            "Este tique ya fue derivado o no se encuentra disponible.",
        )
        return redirect("previsualizar_tique", pk=tique.pk)

    if request.method == "POST":
        form = DerivarTiqueForm(request.POST, instance=tique)

        if form.is_valid():
            with transaction.atomic():
                tique = form.save(commit=False)
                tique.estado = Tique.Estado.A_RESOLUCION
                tique.fecha_derivacion = timezone.now()

                tique.save(
                    update_fields=[
                        "area_destino",
                        "estado",
                        "fecha_derivacion",
                        "fecha_actualizacion",
                    ]
                )

                HistorialTique.objects.create(
                    tique=tique,
                    actor=request.user,
                    accion="Derivación",
                    detalle=(
                        f"Tique derivado al área "
                        f"{tique.area_destino.nombre}."
                    ),
                    estado_anterior=Tique.Estado.NUEVO,
                    estado_nuevo=Tique.Estado.A_RESOLUCION,
                )

            messages.success(
                request,
                f"El tique {tique.folio} fue derivado correctamente.",
            )
            return redirect("previsualizar_tique", pk=tique.pk)

    else:
        form = DerivarTiqueForm(instance=tique)

    return render(
        request,
        "mesa_ayuda/derivar_tique.html",
        {"form": form, "tique": tique},
    )


@login_required
def cerrar_tique(request, pk):
    """Permite al ejecutivo del área resolver y cerrar un tique."""

    if (
        request.user.tipo_usuario
        != Usuario.TipoUsuario.EJECUTIVO_AREA
        or not request.user.area_id
    ):
        registrar_evento(
            request, request.user.pk, "acceso_denegado_403", pk
        )
        raise PermissionDenied(
            "Solo un ejecutivo de área puede cerrar tiques."
        )

    tique = Tique.objects.filter(
        pk=pk,
        area_destino_id=request.user.area_id,
    ).first()
    if not tique:
        registrar_evento(
            request, request.user.pk, "acceso_denegado_404", pk
        )
        raise Http404("Tique no encontrado.")

    if tique.estado != Tique.Estado.A_RESOLUCION:
        messages.error(
            request,
            "Este tique no se encuentra pendiente de resolución.",
        )
        return redirect("previsualizar_tique", pk=tique.pk)

    if request.method == "POST":
        form = CierreTiqueForm(request.POST)

        if form.is_valid():
            with transaction.atomic():
                estado_anterior = tique.estado
                nuevo_estado = form.cleaned_data["estado"]
                observacion = form.cleaned_data[
                    "observacion_cierre"
                ]

                tique.estado = nuevo_estado
                tique.observacion_cierre = observacion
                tique.cerrado_por = request.user
                tique.fecha_cierre = timezone.now()

                tique.save(
                    update_fields=[
                        "estado",
                        "observacion_cierre",
                        "cerrado_por",
                        "fecha_cierre",
                        "fecha_actualizacion",
                    ]
                )

                HistorialTique.objects.create(
                    tique=tique,
                    actor=request.user,
                    accion="Cierre",
                    detalle=(
                        f"Cierre como "
                        f"{tique.get_estado_display()}"
                    ),
                    estado_anterior=estado_anterior,
                    estado_nuevo=nuevo_estado,
                )

            messages.success(
                request,
                f"El tique {tique.folio} fue cerrado correctamente.",
            )
            return redirect("previsualizar_tique", pk=tique.pk)

    else:
        form = CierreTiqueForm()

    return render(
        request,
        "mesa_ayuda/cerrar_tique.html",
        {"form": form, "tique": tique},
    )
