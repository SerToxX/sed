from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (Alerta, Canal, Cliente, ConteoFisico, Movimiento, OrdenCompra, PedidoNoAtendido, Producto,
                      Proveedor, Usuario, Venta)
from ..schemas import ConteoIn, ConteoOut, MovimientoIn, MovimientoOut, OrdenIn, RecepcionIn, VentaIn
from ..security import roles, usuario_actual
from ..services import compras as svc_compras
from ..services import inventario as inv
from ..services import ventas as svc_ventas

router = APIRouter(tags=["operaciones"])


def _producto(db: Session, pid: int) -> Producto:
    p = db.get(Producto, pid)
    if not p or not p.activo:
        raise HTTPException(404, f"Producto {pid} no encontrado o inactivo")
    return p


# ---------- movimientos y kardex
@router.post("/movimientos", response_model=MovimientoOut, status_code=201)
def movimiento(d: MovimientoIn, db: Session = Depends(get_db), u: Usuario = Depends(roles("almacen"))):
    p = _producto(db, d.producto_id)
    delta = d.cantidad if d.tipo == "entrada" else -d.cantidad
    try:
        m = inv.mover_stock(db, p, delta, d.tipo, motivo=d.motivo or "Movimiento manual", usuario_id=u.id)
    except inv.StockInsuficiente as e:
        raise HTTPException(409, str(e))
    inv.recalcular_reorden(db, p, inv.demanda_bulk(db).get(p.id, (0.0, 0.0)))
    inv.cerrar_alertas_resueltas(db, p)
    db.commit()
    return m


@router.get("/productos/{pid}/kardex", response_model=list[MovimientoOut])
def kardex(pid: int, limit: int = Query(200, le=2000), db: Session = Depends(get_db), _=Depends(usuario_actual)):
    _producto(db, pid)
    return db.scalars(select(Movimiento).where(Movimiento.producto_id == pid)
                      .order_by(Movimiento.fecha.desc(), Movimiento.id.desc()).limit(limit)).all()


# ---------- conteos físicos (base del TEI)
@router.post("/conteos", response_model=ConteoOut, status_code=201)
def conteo(d: ConteoIn, db: Session = Depends(get_db), u: Usuario = Depends(roles("almacen"))):
    p = _producto(db, d.producto_id)
    c = ConteoFisico(producto=p, cantidad_sistema=p.stock_actual, cantidad_fisica=d.cantidad_fisica, usuario_id=u.id)
    db.add(c)
    dif = d.cantidad_fisica - p.stock_actual
    if d.ajustar and dif != 0:
        inv.mover_stock(db, p, dif, "ajuste", motivo="Ajuste por conteo físico", usuario_id=u.id, permitir_negativo=True)
        inv.evaluar_alerta(db, p)
        inv.cerrar_alertas_resueltas(db, p)
    db.commit()
    return c


@router.get("/conteos")
def conteos(limit: int = Query(200, le=2000), db: Session = Depends(get_db), _=Depends(usuario_actual)):
    filas = db.scalars(select(ConteoFisico).order_by(ConteoFisico.fecha.desc()).limit(limit)).all()
    return [{"id": c.id, "fecha": c.fecha, "producto_id": c.producto_id, "sku": c.producto.sku,
             "nombre": c.producto.nombre, "cantidad_sistema": c.cantidad_sistema, "cantidad_fisica": c.cantidad_fisica}
            for c in filas]


# ---------- ventas
def _venta_dict(v: Venta, detalle: bool = False) -> dict:
    o = {"id": v.id, "fecha": v.fecha, "canal": v.canal.nombre, "canal_id": v.canal_id,
         "cliente": v.cliente.nombre if v.cliente else None, "total": float(v.total), "estado": v.estado,
         "referencia": v.referencia_externa, "unidades": sum(i.cantidad for i in v.items)}
    if detalle:
        o["items"] = [{"producto_id": i.producto_id, "sku": i.producto.sku, "nombre": i.producto.nombre,
                       "cantidad": i.cantidad, "precio_unitario": float(i.precio_unitario)} for i in v.items]
    return o


@router.post("/ventas", status_code=201)
def crear_venta(d: VentaIn, db: Session = Depends(get_db), u: Usuario = Depends(roles("ventas"))):
    canal = db.get(Canal, d.canal_id)
    if not canal:
        raise HTTPException(404, "Canal no encontrado")
    cliente = db.get(Cliente, d.cliente_id) if d.cliente_id else None
    items = [(_producto(db, i.producto_id), i.cantidad, i.precio_unitario) for i in d.items]
    falt = svc_ventas.faltantes(items)
    if falt:  # la demanda no cubierta queda registrada: es la base del PQS
        svc_ventas.registrar_no_atendidos(db, canal.id, falt, "Stock insuficiente al registrar la venta")
        db.commit()
        raise HTTPException(409, "Stock insuficiente: " + "; ".join(f"{p.sku} (faltan {f})" for p, f in falt))
    v, _ = svc_ventas.registrar_venta(db, canal, items, cliente, usuario_id=u.id)
    db.commit()
    return _venta_dict(v, True)


@router.get("/ventas")
def ventas(desde: datetime | None = None, hasta: datetime | None = None, canal_id: int | None = None,
           limit: int = Query(200, le=2000), offset: int = 0,
           db: Session = Depends(get_db), _=Depends(roles("ventas"))):
    s = select(Venta).order_by(Venta.fecha.desc(), Venta.id.desc())
    if desde:
        s = s.where(Venta.fecha >= desde)
    if hasta:
        s = s.where(Venta.fecha <= hasta)
    if canal_id:
        s = s.where(Venta.canal_id == canal_id)
    return [_venta_dict(v) for v in db.scalars(s.limit(limit).offset(offset))]


@router.get("/ventas/{vid}")
def venta(vid: int, db: Session = Depends(get_db), _=Depends(roles("ventas"))):
    v = db.get(Venta, vid)
    if not v:
        raise HTTPException(404, "Venta no encontrada")
    return _venta_dict(v, True)


@router.get("/no-atendidos")
def no_atendidos(limit: int = Query(200, le=2000), db: Session = Depends(get_db), _=Depends(roles("ventas"))):
    filas = db.scalars(select(PedidoNoAtendido).order_by(PedidoNoAtendido.fecha.desc()).limit(limit)).all()
    return [{"id": n.id, "fecha": n.fecha, "sku": n.producto.sku, "nombre": n.producto.nombre,
             "cantidad": n.cantidad, "motivo": n.motivo} for n in filas]


# ---------- compras
def _orden_dict(o: OrdenCompra, detalle: bool = False) -> dict:
    d = {"id": o.id, "proveedor_id": o.proveedor_id, "proveedor": o.proveedor.nombre, "estado": o.estado,
         "fecha_emision": o.fecha_emision, "fecha_recepcion": o.fecha_recepcion, "total": float(o.total),
         "unidades": sum(i.cantidad for i in o.items)}
    if detalle:
        d["items"] = [{"producto_id": i.producto_id, "sku": i.producto.sku, "nombre": i.producto.nombre,
                       "cantidad": i.cantidad, "cantidad_recibida": i.cantidad_recibida,
                       "costo_unitario": float(i.costo_unitario)} for i in o.items]
    return d


@router.post("/compras", status_code=201)
def crear_orden(d: OrdenIn, db: Session = Depends(get_db), u: Usuario = Depends(roles("almacen"))):
    if not db.get(Proveedor, d.proveedor_id):
        raise HTTPException(404, "Proveedor no encontrado")
    lineas = [(_producto(db, i.producto_id), i.cantidad, i.precio_unitario) for i in d.items]
    o = svc_compras.crear_orden(db, d.proveedor_id, lineas, usuario_id=u.id)
    db.commit()
    return _orden_dict(o, True)


@router.get("/compras")
def compras(estado: str | None = None, limit: int = Query(200, le=2000), db: Session = Depends(get_db),
            _=Depends(roles("almacen"))):
    s = select(OrdenCompra).order_by(OrdenCompra.fecha_emision.desc())
    if estado:
        s = s.where(OrdenCompra.estado == estado)
    return [_orden_dict(o) for o in db.scalars(s.limit(limit))]


@router.get("/compras/{oid}")
def compra(oid: int, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    o = db.get(OrdenCompra, oid)
    if not o:
        raise HTTPException(404, "Orden no encontrada")
    return _orden_dict(o, True)


@router.post("/compras/{oid}/recepcion")
def recepcion(oid: int, d: RecepcionIn, db: Session = Depends(get_db), u: Usuario = Depends(roles("almacen"))):
    o = db.get(OrdenCompra, oid)
    if not o:
        raise HTTPException(404, "Orden no encontrada")
    try:
        svc_compras.recibir_orden(db, o, d.recibido, usuario_id=u.id)
    except ValueError as e:
        raise HTTPException(409, str(e))
    db.commit()
    return _orden_dict(o, True)


@router.post("/compras/{oid}/cancelar")
def cancelar(oid: int, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    o = db.get(OrdenCompra, oid)
    if not o:
        raise HTTPException(404, "Orden no encontrada")
    if o.estado != "emitida":
        raise HTTPException(409, "Solo se pueden cancelar órdenes emitidas")
    o.estado = "cancelada"
    db.commit()
    return _orden_dict(o)


# ---------- alertas de reposición
@router.get("/alertas")
def alertas(estado: str = "abierta", db: Session = Depends(get_db), _=Depends(usuario_actual)):
    filas = db.scalars(select(Alerta).where(Alerta.estado == estado).order_by(Alerta.fecha.desc())).all()
    out = []
    for a in filas:
        p = a.producto
        s = inv.sugerencia_compra(db, p)
        out.append({"id": a.id, "fecha": a.fecha, "producto_id": p.id, "sku": p.sku, "nombre": p.nombre,
                    "stock": p.stock_actual, "punto_reorden": p.punto_reorden, "sugerida": s["sugerida"],
                    "en_transito": s["en_transito"], "proveedor_id": p.proveedor_id,
                    "proveedor": p.proveedor.nombre if p.proveedor else None})
    return out


@router.post("/alertas/{aid}/atender")
def atender(aid: int, db: Session = Depends(get_db), _=Depends(roles("almacen"))):
    a = db.get(Alerta, aid)
    if not a:
        raise HTTPException(404, "Alerta no encontrada")
    a.estado = "atendida"
    db.commit()
    return {"ok": True}
