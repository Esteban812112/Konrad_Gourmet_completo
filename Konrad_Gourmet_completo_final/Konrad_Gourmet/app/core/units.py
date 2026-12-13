"""Unidades de medida: familias compatibles y conversión.

Regla del proyecto (Grupo 1): cada ingrediente tiene una unidad base (`Ingredient.unit`) y el inventario,
las solicitudes y las cotizaciones se expresan siempre en ella. Una receta puede expresarse en otra unidad
de la MISMA familia (p. ej. 200 g de un ingrediente cuya base es kg); la conversión es automática.
Convertir entre familias distintas (kg ↔ unidades) no es posible y se rechaza.
"""

from decimal import Decimal

# alias → (familia, factor a la unidad de referencia de la familia)
_UNIDADES: dict[str, tuple[str, Decimal]] = {}


def _registrar(familia: str, factor: str, *alias: str) -> None:
    for nombre in alias:
        _UNIDADES[nombre] = (familia, Decimal(factor))


_registrar("masa", "0.001", "mg", "miligramo", "miligramos")
_registrar("masa", "1", "g", "gr", "gramo", "gramos")
_registrar("masa", "1000", "kg", "kilo", "kilos", "kilogramo", "kilogramos")
_registrar("masa", "453.59237", "lb", "libra", "libras")
_registrar("volumen", "1", "ml", "mililitro", "mililitros", "cc")
_registrar("volumen", "1000", "l", "lt", "litro", "litros")
_registrar("conteo", "1", "u", "un", "und", "unidad", "unidades")
_registrar("conteo", "12", "docena", "docenas")


def _normalizar(unidad: str) -> str:
    return (unidad or "").strip().lower().rstrip(".")


def familia(unidad: str) -> str:
    """Familia de la unidad; las desconocidas forman una familia propia (solo convierten consigo mismas)."""
    nombre = _normalizar(unidad)
    return _UNIDADES[nombre][0] if nombre in _UNIDADES else f"otra:{nombre}"


def son_compatibles(origen: str, destino: str) -> bool:
    return _normalizar(origen) == _normalizar(destino) or familia(origen) == familia(destino)


def convertir(cantidad, origen: str, destino: str) -> Decimal:
    """Convierte `cantidad` de `origen` a `destino` o lanza ValueError si son incompatibles."""
    cantidad = Decimal(str(cantidad))
    if _normalizar(origen) == _normalizar(destino):
        return cantidad
    if not son_compatibles(origen, destino) or _normalizar(origen) not in _UNIDADES:
        raise ValueError(f"No se puede convertir de «{origen}» a «{destino}»: unidades incompatibles.")
    return cantidad * _UNIDADES[_normalizar(origen)][1] / _UNIDADES[_normalizar(destino)][1]


# Unidad de referencia de cada familia para comparar demanda (indicadores BAM).
_BASE_FAMILIA = {"masa": "kg", "volumen": "l", "conteo": "unidad"}


def a_unidad_de_familia(cantidad, unidad: str) -> tuple[Decimal, str]:
    """Normaliza a la unidad de referencia de la familia (kg, l, unidad). Devuelve (cantidad, unidad)."""
    fam = familia(unidad)
    base = _BASE_FAMILIA.get(fam)
    if base is None:
        return Decimal(str(cantidad)), _normalizar(unidad)
    return convertir(cantidad, unidad, base), base
