from django import forms
from .models import Tique, TipoTique, Criticidad, Area, Usuario

class TiqueForm(forms.ModelForm):
    """Formulario para registrar un tique."""

    class Meta:
        model = Tique
        fields = [
            "cliente_nombre",
            "cliente_rut",
            "cliente_telefono",
            "cliente_correo",
            "tipo",
            "criticidad",
            "detalle_servicio",
            "detalle_problema",
        ]

        labels = {
            "cliente_nombre": "Nombre del cliente",
            "cliente_rut": "RUT del cliente",
            "cliente_telefono": "Teléfono de contacto",
            "cliente_correo": "Correo electrónico",
            "tipo": "Tipo de tique",
            "criticidad": "Criticidad",
            "detalle_servicio": "Detalle del servicio",
            "detalle_problema": "Detalle del problema",
        }

        widgets = {
            "cliente_nombre": forms.TextInput(
                attrs={"class": "form-control", "maxlength": 150}
            ),
            "cliente_rut": forms.TextInput(
                attrs={
                    "class": "form-control",
                    "placeholder": "Ej.: 12345678-5",
                    "maxlength": 12,
                }
            ),
            "cliente_telefono": forms.TextInput(
                attrs={"class": "form-control", "maxlength": 25}
            ),
            "cliente_correo": forms.EmailInput(
                attrs={"class": "form-control"}
            ),
            "tipo": forms.Select(attrs={"class": "form-control"}),
            "criticidad": forms.Select(
                attrs={"class": "form-control"}
            ),
            "detalle_servicio": forms.Textarea(
                attrs={"class": "form-control", "rows": 3}
            ),
            "detalle_problema": forms.Textarea(
                attrs={"class": "form-control", "rows": 5}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["tipo"].queryset = TipoTique.objects.filter(
            activo=True
        )
        self.fields["criticidad"].queryset = Criticidad.objects.filter(
            activo=True
        )
    def clean_cliente_rut(self):
        """Valida y normaliza el RUT chileno."""

        rut = self.cleaned_data.get("cliente_rut", "")
        rut = rut.strip().upper()

        # Acepta RUT escrito con puntos y guion.
        rut = rut.replace(".", "").replace("-", "").replace(" ", "")

        # Un RUT habitual tiene 7 u 8 dígitos antes del DV.
        if len(rut) not in (8, 9):
            raise forms.ValidationError(
                "El RUT debe contener 7 u 8 dígitos "
                "antes del dígito verificador."
            )

        cuerpo = rut[:-1]
        digito_verificador = rut[-1]

        if not cuerpo.isdigit():
            raise forms.ValidationError(
                "El cuerpo del RUT debe contener solamente números."
            )

        if not (
            digito_verificador.isdigit()
            or digito_verificador == "K"
        ):
            raise forms.ValidationError(
                "El dígito verificador debe ser un número o K."
            )

        # Calcula el dígito verificador mediante módulo 11.
        suma = 0
        multiplicador = 2

        for digito in reversed(cuerpo):
            suma += int(digito) * multiplicador

            multiplicador += 1
            if multiplicador > 7:
                multiplicador = 2

        resultado = 11 - (suma % 11)

        if resultado == 11:
            esperado = "0"
        elif resultado == 10:
            esperado = "K"
        else:
            esperado = str(resultado)

        if digito_verificador != esperado:
            raise forms.ValidationError(
                "El RUT ingresado no es válido. "
                "Comprueba el dígito verificador."
            )

        # Guarda el RUT normalizado, por ejemplo: 12345678-5.
        return f"{cuerpo}-{digito_verificador}"

class DerivarTiqueForm(forms.ModelForm):
    """Permite seleccionar el área que resolverá el tique."""

    class Meta:
        model = Tique
        fields = ["area_destino"]
        labels = {
            "area_destino": "Área responsable de la resolución",
        }
        widgets = {
            "area_destino": forms.Select(
                attrs={"class": "form-control"}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["area_destino"].queryset = Area.objects.filter(
            activo=True
        )
        self.fields["area_destino"].empty_label = (
            "Selecciona un área"
        )


class CierreTiqueForm(forms.Form):
    """Permite registrar el resultado y la observación del cierre."""

    ESTADOS_CIERRE = [
        (Tique.Estado.RESUELTO, "Resuelto"),
        (Tique.Estado.NO_APLICABLE, "No aplicable"),
    ]

    estado = forms.ChoiceField(
        choices=ESTADOS_CIERRE,
        label="Resultado del tique",
        widget=forms.Select(attrs={"class": "form-control"}),
    )

    observacion_cierre = forms.CharField(
        label="Observación de cierre",
        required=True,
        widget=forms.Textarea(
            attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": (
                    "Describe las acciones realizadas "
                    "o el motivo de no aplicabilidad."
                ),
            }
        ),
    )
class ReporteTiqueForm(forms.Form):
    """Filtros para consultar los tiques del sistema."""

    fecha_creacion = forms.DateField(
        label="Fecha de creación",
        required=False,
        widget=forms.DateInput(
            attrs={
                "type": "date",
                "class": "form-control",
            }
        ),
    )

    criticidad = forms.ModelChoiceField(
        label="Criticidad",
        queryset=Criticidad.objects.all(),
        required=False,
        empty_label="Todas las criticidades",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )

    tipo = forms.ModelChoiceField(
        label="Tipo de tique",
        queryset=TipoTique.objects.all(),
        required=False,
        empty_label="Todos los tipos",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )

    creado_por = forms.ModelChoiceField(
        label="Ejecutivo que creó el tique",
        queryset=Usuario.objects.all().order_by("username"),
        required=False,
        empty_label="Todos los ejecutivos",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )

    cerrado_por = forms.ModelChoiceField(
        label="Ejecutivo que cerró el tique",
        queryset=Usuario.objects.all().order_by("username"),
        required=False,
        empty_label="Todos los ejecutivos",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )

    area_destino = forms.ModelChoiceField(
        label="Área de destino",
        queryset=Area.objects.all(),
        required=False,
        empty_label="Todas las áreas",
        widget=forms.Select(
            attrs={"class": "form-control"}
        ),
    )
