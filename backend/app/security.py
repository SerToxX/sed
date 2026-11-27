from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Usuario

bearer = HTTPBearer(auto_error=False)
ROLES = ("administrador", "almacen", "ventas")


def hash_password(p: str) -> str:
    return bcrypt.hashpw(p.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(p: str, h: str) -> bool:
    try:
        return bcrypt.checkpw(p.encode()[:72], h.encode())
    except ValueError:
        return False


def crear_token(u: Usuario) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.TOKEN_MINUTES)
    return jwt.encode({"sub": str(u.id), "rol": u.rol, "exp": exp}, settings.SECRET_KEY, algorithm="HS256")


def usuario_actual(cred: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> Usuario:
    if not cred:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "No autenticado")
    try:
        data = jwt.decode(cred.credentials, settings.SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesión inválida o vencida")
    u = db.get(Usuario, int(data["sub"]))
    if not u or not u.activo:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Usuario inactivo")
    return u


def roles(*permitidos: str):
    """Dependencia que exige uno de los roles indicados. El administrador siempre tiene acceso."""
    def dep(u: Usuario = Depends(usuario_actual)) -> Usuario:
        if u.rol != "administrador" and u.rol not in permitidos:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Sin permiso para esta operación")
        return u
    return dep
