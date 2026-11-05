import re
import unicodedata

from django.core.exceptions import ValidationError


def validar_rut(valor):
    match = re.fullmatch(
        r"\s*((?:[0-9]{1,2}(?:\.[0-9]{3}){2}|[0-9]{7,8}))-?([0-9kK])\s*",
        str(valor),
    )
    if not match:
        raise ValidationError(
            "Ingresa un RUT con 7 u 8 dígitos y un dígito verificador válido."
        )

    cuerpo = match.group(1).replace(".", "")
    digito_verificador = match.group(2).upper()
    suma = 0
    multiplicador = 2
    for digito in reversed(cuerpo):
        suma += int(digito) * multiplicador
        multiplicador = 2 if multiplicador == 7 else multiplicador + 1

    resultado = 11 - (suma % 11)
    esperado = "0" if resultado == 11 else "K" if resultado == 10 else str(resultado)
    if digito_verificador != esperado:
        raise ValidationError("El RUT ingresado no es válido.")

    return f"{cuerpo}-{digito_verificador}"


def validar_telefono(valor):
    telefono = re.sub(r"[\s-]", "", str(valor).strip())
    if telefono.startswith("+56"):
        telefono = telefono[3:]
    elif telefono.startswith("56"):
        telefono = telefono[2:]
    if not re.fullmatch(r"9[0-9]{8}", telefono):
        raise ValidationError(
            "Ingresa un móvil chileno de 9 dígitos que comience con 9."
        )
    return telefono


def validar_nombre(valor):
    nombre = unicodedata.normalize("NFC", str(valor).strip())
    if not 2 <= len(nombre) <= 150:
        raise ValidationError("El nombre debe tener entre 2 y 150 caracteres.")
    if any(
        not (caracter.isalpha() or caracter in " .-'’")
        for caracter in nombre
    ):
        raise ValidationError(
            "El nombre solo puede incluir letras, espacios, punto, guion y apóstrofo."
        )
    return nombre


def validar_texto_acotado(valor, minimo, maximo):
    texto = str(valor).strip()
    if not minimo <= len(texto) <= maximo:
        raise ValidationError(
            f"El texto debe tener entre {minimo} y {maximo} caracteres."
        )
    return texto
