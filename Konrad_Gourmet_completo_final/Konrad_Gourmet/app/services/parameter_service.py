import re
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.decorators import auditar, registrar_errores
from app.models.parameter import Parameter
from app.repositories.parameter_repository import ParameterRepository

# clave: (valor por defecto, descripción)
DEFAULTS: dict[str, tuple[str, str]] = {
    "umbral_alarma_inventario": ("25", "Porcentaje del stock de referencia que dispara la alarma de inventario"),
    "rechazo_sobreprecio": ("25", "Porcentaje por encima del precio estándar a partir del cual se RECHAZA una cotización"),
    "sospechosa_descuento": ("50", "Porcentaje por debajo del precio estándar a partir del cual una cotización es SOSPECHOSA"),
    "hora_descuento_diario": ("23:00", "Hora (HH:MM) de ejecución del descuento diario de inventario"),
    "nombre_marca": ("Konrad Gourmet", "Nombre de marca mostrado en la interfaz"),
    "color_primario": ("#7a2433", "Color primario de la interfaz (hex)"),
    "color_secundario": ("#b8935a", "Color secundario / de acento de la interfaz (hex)"),
    "logo_url": ("", "Logo: dirección https://… o /static/img/… de una imagen (vacío = logo por defecto)"),
    "eslogan": ("Cocina de autor, compras con criterio", "Frase corta que se muestra al pie del menú"),
    "descuento_promocion": ("10", "Porcentaje de descuento sugerido en los correos de promociones (1 a 100)"),
    "hora_promociones": ("08:00", "Hora (HH:MM) del envío semanal (lunes) de promociones a los jefes de cocina"),
}
_NUMERICOS = {"umbral_alarma_inventario", "rechazo_sobreprecio", "sospechosa_descuento"}


class ParameterService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = ParameterRepository(db)

    def ensure_defaults(self) -> None:
        creado = False
        for key, (value, description) in DEFAULTS.items():
            if self.repository.get(key) is None:
                self.repository.add(Parameter(key=key, value=value, description=description))
                creado = True
        if creado:
            self.db.commit()

    def get(self, key: str) -> str:
        parameter = self.repository.get(key)
        if parameter is not None:
            return parameter.value
        if key in DEFAULTS:
            return DEFAULTS[key][0]
        raise ValueError(f"Parámetro desconocido: {key}")

    def get_decimal(self, key: str) -> Decimal:
        return Decimal(self.get(key))

    def list_parameters(self) -> list[Parameter]:
        self.ensure_defaults()
        return self.repository.list_all()

    @registrar_errores
    @auditar("ACTUALIZAR_PARAMETRO", "Parametro", detalle=lambda r: f"{r.key}={r.value}")
    def set_value(self, key: str, value: str, *, actor_id: int | None = None) -> Parameter:
        if key not in DEFAULTS:
            raise ValueError(f"Parámetro desconocido: {key}")
        value = str(value).strip()
        if key in _NUMERICOS:
            try:
                number = Decimal(value)
            except InvalidOperation:
                raise ValueError("El valor debe ser numérico.") from None
            if not (Decimal(0) < number <= Decimal(1000)):
                raise ValueError("El porcentaje debe ser mayor que 0 y menor o igual a 1000.")
        elif key == "descuento_promocion":
            try:
                number = Decimal(value)
            except InvalidOperation:
                raise ValueError("El valor debe ser numérico.") from None
            if not (Decimal(0) < number <= Decimal(100)):
                raise ValueError("El descuento debe ser mayor que 0 y menor o igual a 100.")
        elif key in ("hora_descuento_diario", "hora_promociones"):
            if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", value):
                raise ValueError("La hora debe tener formato HH:MM (24 horas).")
        elif key in ("color_primario", "color_secundario"):
            if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
                raise ValueError("El color debe ser hexadecimal, por ejemplo #7a2433.")
        elif key == "logo_url":
            # Vacío = logo por defecto. Solo https o archivos propios: nunca javascript:, data: ni http plano.
            if value and not re.fullmatch(r"(https://|/static/)[^\s\"'<>\\]+", value):
                raise ValueError("El logo debe ser una dirección https://… o una ruta /static/… sin espacios.")
            if len(value) > 255:
                raise ValueError("La dirección del logo es demasiado larga (máximo 255 caracteres).")
        elif key == "eslogan":
            if not value:
                raise ValueError("El eslogan no puede estar vacío.")
            if len(value) > 120:
                raise ValueError("El eslogan admite máximo 120 caracteres.")
        elif not value:
            raise ValueError("El valor no puede estar vacío.")
        parameter = self.repository.get(key)
        if parameter is None:
            parameter = Parameter(key=key, value=value, description=DEFAULTS[key][1])
            self.repository.add(parameter)
        else:
            parameter.value = value
        self.db.commit()
        return parameter
