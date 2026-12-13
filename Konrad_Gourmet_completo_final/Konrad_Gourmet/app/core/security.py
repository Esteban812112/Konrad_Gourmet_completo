import re

from passlib.context import CryptContext

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def validate_password_policy(password: str) -> None:
    """Política de complejidad (RNF-SEG-03). Lanza ValueError si no cumple."""
    problemas = []
    if len(password) < 8:
        problemas.append("al menos 8 caracteres")
    if not re.search(r"[a-z]", password):
        problemas.append("una minúscula")
    if not re.search(r"[A-Z]", password):
        problemas.append("una mayúscula")
    if not re.search(r"\d", password):
        problemas.append("un número")
    if problemas:
        raise ValueError("La contraseña debe tener " + ", ".join(problemas) + ".")


def hash_password(password: str) -> str:
    if len(password) < 8:
        raise ValueError("La contraseña debe tener al menos 8 caracteres.")
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)
