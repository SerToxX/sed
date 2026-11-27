from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Canal, Categoria, Cliente, Producto, Proveedor
from ..schemas import (CategoriaIn, CategoriaOut, ClienteIn, ClienteOut, ProductoIn, ProductoOut, ProveedorIn,
                       ProveedorOut)
from ..security import roles, usuario_actual

router = APIRouter(tags=["catálogo"])


def _prod(p: Producto) -> ProductoOut:
    o = ProductoOut.model_validate(p)
    o.categoria_nombre = p.categoria.nombre if p.categoria else None
    o.proveedor_nombre = p.proveedor.nombre if p.proveedor else None
    return o


# ---------- categorías
@router.get("/categorias", response_model=list[CategoriaOut])
def categorias(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    return db.scalars(select(Categoria).order_by(Categoria.nombre)).all()


@router.post("/categorias", response_model=CategoriaOut, status_code=201)
def crear_categoria(d: CategoriaIn, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    if db.scalar(select(Categoria).where(Categoria.nombre == d.nombre)):
        raise HTTPException(409, "La categoría ya existe")
    c = Categoria(nombre=d.nombre)
    db.add(c)
    db.commit()
    return c


# ---------- canales
@router.get("/canales")
def canales(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    return [{"id": c.id, "nombre": c.nombre, "tipo": c.tipo} for c in db.scalars(select(Canal))]


# ---------- productos
@router.get("/productos")
def productos(q: str | None = None, solo_alertas: bool = False, activos: bool = True,
              limit: int = Query(200, le=1000), offset: int = 0,
              db: Session = Depends(get_db), _=Depends(usuario_actual)):
    s = select(Producto).order_by(Producto.nombre)
    if q:
        s = s.where(or_(Producto.nombre.ilike(f"%{q}%"), Producto.sku.ilike(f"%{q}%")))
    if activos:
        s = s.where(Producto.activo.is_(True))
    if solo_alertas:
        s = s.where(Producto.punto_reorden > 0, Producto.stock_actual <= Producto.punto_reorden)
    filas = db.scalars(s.limit(limit).offset(offset)).all()
    return [_prod(p) for p in filas]


@router.get("/productos/{pid}", response_model=ProductoOut)
def producto(pid: int, db: Session = Depends(get_db), _=Depends(usuario_actual)):
    p = db.get(Producto, pid)
    if not p:
        raise HTTPException(404, "Producto no encontrado")
    return _prod(p)


@router.post("/productos", response_model=ProductoOut, status_code=201)
def crear_producto(d: ProductoIn, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    if db.scalar(select(Producto).where(Producto.sku == d.sku)):
        raise HTTPException(409, "Ya existe un producto con ese SKU")
    p = Producto(**d.model_dump())
    db.add(p)
    db.commit()
    return _prod(p)


@router.put("/productos/{pid}", response_model=ProductoOut)
def editar_producto(pid: int, d: ProductoIn, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    p = db.get(Producto, pid)
    if not p:
        raise HTTPException(404, "Producto no encontrado")
    otro = db.scalar(select(Producto).where(Producto.sku == d.sku, Producto.id != pid))
    if otro:
        raise HTTPException(409, "Ya existe otro producto con ese SKU")
    for k, v in d.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return _prod(p)


# ---------- proveedores
@router.get("/proveedores", response_model=list[ProveedorOut])
def proveedores(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    return db.scalars(select(Proveedor).order_by(Proveedor.nombre)).all()


@router.post("/proveedores", response_model=ProveedorOut, status_code=201)
def crear_proveedor(d: ProveedorIn, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    p = Proveedor(**d.model_dump())
    db.add(p)
    db.commit()
    return p


@router.put("/proveedores/{pid}", response_model=ProveedorOut)
def editar_proveedor(pid: int, d: ProveedorIn, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    p = db.get(Proveedor, pid)
    if not p:
        raise HTTPException(404, "Proveedor no encontrado")
    for k, v in d.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return p


# ---------- clientes
@router.get("/clientes", response_model=list[ClienteOut])
def clientes(q: str | None = None, limit: int = Query(200, le=1000), offset: int = 0,
             db: Session = Depends(get_db), _=Depends(roles("ventas"))):
    s = select(Cliente).order_by(Cliente.nombre)
    if q:
        s = s.where(or_(Cliente.nombre.ilike(f"%{q}%"), Cliente.documento.ilike(f"%{q}%")))
    return db.scalars(s.limit(limit).offset(offset)).all()


@router.post("/clientes", response_model=ClienteOut, status_code=201)
def crear_cliente(d: ClienteIn, db: Session = Depends(get_db), _=Depends(roles("ventas"))):
    c = Cliente(**d.model_dump())
    db.add(c)
    db.commit()
    return c
