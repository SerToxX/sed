"""Recepción de datos desde Sedia. Se autentica con la cabecera X-API-Key (no con usuario)."""
import hmac
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Canal, Categoria, Cliente, Producto
from ..schemas import SediaNoAtendidoIn, SediaPedidoIn, SediaProductoIn
from ..services import ventas as svc_ventas

router = APIRouter(prefix="/ingest/sedia", tags=["integración Sedia"])


def clave_sedia(x_api_key: str = Header(default="")):
    if not x_api_key or not hmac.compare_digest(x_api_key, settings.SEDIA_API_KEY):
        raise HTTPException(401, "API key inválida")


def _canal(db: Session) -> Canal:
    c = db.scalar(select(Canal).where(Canal.nombre == "Sedia"))
    if not c:
        raise HTTPException(500, "Falta el canal Sedia: ejecuta `python -m app.cli init`")
    return c


def _producto(db: Session, codigo: str | None, sku: str | None) -> Producto:
    p = None
    if codigo:
        p = db.scalar(select(Producto).where(Producto.codigo_externo == codigo))
    if not p and sku:
        p = db.scalar(select(Producto).where(Producto.sku == sku))
    if not p:
        raise HTTPException(422, f"Producto desconocido en el sistema (codigo_externo={codigo}, sku={sku})")
    return p


@router.post("/productos", dependencies=[Depends(clave_sedia)])
def productos(lote: list[SediaProductoIn], db: Session = Depends(get_db)):
    """Crea o actualiza productos de Sedia. No modifica el stock: el stock lo gobierna el hub."""
    creados = actualizados = 0
    for d in lote:
        p = db.scalar(select(Producto).where(Producto.codigo_externo == d.codigo_externo)) \
            or db.scalar(select(Producto).where(Producto.sku == d.sku))
        cat = None
        if d.categoria:
            cat = db.scalar(select(Categoria).where(Categoria.nombre == d.categoria))
            if not cat:
                cat = Categoria(nombre=d.categoria)
                db.add(cat)
                db.flush()
        if p:
            p.codigo_externo, p.nombre, p.precio, p.activo = d.codigo_externo, d.nombre, d.precio, d.activo
            if d.costo is not None:
                p.costo = d.costo
            if cat:
                p.categoria_id = cat.id
            actualizados += 1
        else:
            db.add(Producto(sku=d.sku, codigo_externo=d.codigo_externo, nombre=d.nombre, precio=d.precio,
                            costo=d.costo or 0, categoria_id=cat.id if cat else None, activo=d.activo))
            creados += 1
    db.commit()
    return {"creados": creados, "actualizados": actualizados}


@router.post("/pedidos", dependencies=[Depends(clave_sedia)], status_code=201)
def pedido(d: SediaPedidoIn, db: Session = Depends(get_db)):
    """Registra un pedido pagado de Sedia. Es idempotente por `referencia`."""
    canal = _canal(db)
    cliente = None
    if d.cliente:
        if d.cliente.documento:
            cliente = db.scalar(select(Cliente).where(Cliente.documento == d.cliente.documento))
        if not cliente:
            cliente = Cliente(**d.cliente.model_dump())
            db.add(cliente)
            db.flush()
    items = [(_producto(db, i.codigo_externo, i.sku), i.cantidad, i.precio_unitario) for i in d.items]
    v, creada = svc_ventas.registrar_venta(db, canal, items, cliente, fecha=d.fecha or datetime.now(),
                                           referencia=d.referencia, ya_cobrada=True)
    db.commit()
    return {"id": v.id, "creada": creada}


@router.post("/no-atendidos", dependencies=[Depends(clave_sedia)], status_code=201)
def no_atendidos(lote: list[SediaNoAtendidoIn], db: Session = Depends(get_db)):
    """Intentos de compra que Sedia bloqueó por producto agotado (alimentan el PQS)."""
    canal = _canal(db)
    for d in lote:
        p = _producto(db, d.codigo_externo, d.sku)
        svc_ventas.registrar_no_atendidos(db, canal.id, [(p, d.cantidad)], d.motivo or "Producto agotado en Sedia",
                                          d.fecha)
    db.commit()
    return {"registrados": len(lote)}


@router.get("/stock", dependencies=[Depends(clave_sedia)])
def stock(db: Session = Depends(get_db)):
    """Stock actual por producto, para que Sedia pueda bloquear o mostrar disponibilidad."""
    return [{"codigo_externo": p.codigo_externo, "sku": p.sku, "stock": p.stock_actual}
            for p in db.scalars(select(Producto).where(Producto.activo.is_(True)))]
