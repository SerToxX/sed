from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Usuario
from ..schemas import LoginIn, UsuarioIn, UsuarioOut
from ..security import crear_token, hash_password, roles, usuario_actual, verify_password

router = APIRouter(tags=["auth"])


@router.post("/auth/login")
def login(datos: LoginIn, db: Session = Depends(get_db)):
    u = db.scalar(select(Usuario).where(Usuario.email == datos.email.strip().lower()))
    if not u or not u.activo or not verify_password(datos.password, u.password_hash):
        raise HTTPException(401, "Correo o contraseña incorrectos")
    return {"access_token": crear_token(u), "usuario": UsuarioOut.model_validate(u)}


@router.get("/auth/me", response_model=UsuarioOut)
def me(u: Usuario = Depends(usuario_actual)):
    return u


@router.get("/usuarios", response_model=list[UsuarioOut])
def listar(db: Session = Depends(get_db), _=Depends(roles())):
    return db.scalars(select(Usuario).order_by(Usuario.nombre)).all()


@router.post("/usuarios", response_model=UsuarioOut, status_code=201)
def crear(datos: UsuarioIn, db: Session = Depends(get_db), _=Depends(roles())):
    email = datos.email.strip().lower()
    if db.scalar(select(Usuario).where(Usuario.email == email)):
        raise HTTPException(409, "Ya existe un usuario con ese correo")
    u = Usuario(nombre=datos.nombre, email=email, password_hash=hash_password(datos.password), rol=datos.rol)
    db.add(u)
    db.commit()
    return u


@router.patch("/usuarios/{uid}/activo", response_model=UsuarioOut)
def activar(uid: int, activo: bool, db: Session = Depends(get_db), actual: Usuario = Depends(roles())):
    u = db.get(Usuario, uid)
    if not u:
        raise HTTPException(404, "Usuario no encontrado")
    if u.id == actual.id and not activo:
        raise HTTPException(400, "No puedes desactivar tu propia cuenta")
    u.activo = activo
    db.commit()
    return u
