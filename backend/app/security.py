# Hash de contraseñas con argon2.
# Las dependencias de sesión y rol se implementan en RF-04.
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_ph = PasswordHasher()


def hashear_contrasena(contrasena: str) -> str:
    return _ph.hash(contrasena)


def verificar_contrasena(hash_guardado: str, contrasena: str) -> bool:
    try:
        _ph.verify(hash_guardado, contrasena)
        return True
    except VerifyMismatchError:
        return False
