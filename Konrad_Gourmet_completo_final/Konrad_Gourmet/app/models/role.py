from enum import Enum

class UserRole(str, Enum):
    ADMINISTRADOR = "administrador"
    JEFE_COCINA = "jefe_cocina"
    MESERO = "mesero"
    AUXILIAR_COMPRAS = "auxiliar_compras"
    DIRECTOR_COMPRAS = "director_compras"
    DIRECTOR_COMERCIAL = "director_comercial"

ROLE_LABELS = {
    UserRole.ADMINISTRADOR.value: "Administrador",
    UserRole.JEFE_COCINA.value: "Jefe de cocina",
    UserRole.MESERO.value: "Mesero",
    UserRole.AUXILIAR_COMPRAS.value: "Auxiliar de compras",
    UserRole.DIRECTOR_COMPRAS.value: "Director de compras",
    UserRole.DIRECTOR_COMERCIAL.value: "Director comercial",
}
