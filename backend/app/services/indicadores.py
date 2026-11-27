"""Indicadores de la investigación: TEI, rotación de inventario, PQS y TPR."""
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import ConteoFisico, Movimiento, OrdenCompra, PedidoNoAtendido, Producto, Venta, VentaItem


def _fin(d: datetime) -> datetime:
    return d.replace(hour=23, minute=59, second=59)


def tei(db: Session, desde: datetime, hasta: datetime) -> float | None:
    """(Unidades registradas correctamente / unidades físicas contadas) × 100.
    Las unidades correctas de cada conteo son min(sistema, físico)."""
    rows = db.execute(select(ConteoFisico.cantidad_sistema, ConteoFisico.cantidad_fisica)
                      .where(ConteoFisico.fecha >= desde, ConteoFisico.fecha <= _fin(hasta))).all()
    fis = sum(r[1] for r in rows)
    if not rows or fis <= 0:
        return None
    return round(sum(min(r[0], r[1]) for r in rows) / fis * 100, 2)


def _valor_inventario_a(db: Session, fecha: datetime) -> float:
    """Valor del inventario (a costo) en una fecha, reconstruido desde los movimientos posteriores."""
    post = dict(db.execute(select(Movimiento.producto_id, func.sum(Movimiento.cantidad))
                           .where(Movimiento.fecha > fecha).group_by(Movimiento.producto_id)).all())
    total = 0.0
    for pid, stock, costo in db.execute(select(Producto.id, Producto.stock_actual, Producto.costo)):
        total += max(stock - int(post.get(pid, 0) or 0), 0) * float(costo)
    return total


def rotacion(db: Session, desde: datetime, hasta: datetime) -> dict:
    """Costo de ventas del periodo / valor promedio del inventario (inicio y fin)."""
    costo_ventas = float(db.scalar(
        select(func.coalesce(func.sum(VentaItem.cantidad * VentaItem.costo_unitario), 0))
        .join(Venta, Venta.id == VentaItem.venta_id)
        .where(Venta.estado == "completada", Venta.fecha >= desde, Venta.fecha <= _fin(hasta))) or 0)
    prom = (_valor_inventario_a(db, desde) + _valor_inventario_a(db, _fin(hasta))) / 2
    dias = max((hasta.date() - desde.date()).days + 1, 1)
    rot = costo_ventas / prom if prom > 0 else None
    return {"rotacion": round(rot, 3) if rot is not None else None,
            "dias_inventario": round(dias / rot, 1) if rot else None,
            "costo_ventas": round(costo_ventas, 2), "inventario_promedio": round(prom, 2)}


def pqs(db: Session, desde: datetime, hasta: datetime) -> dict:
    """% de pedidos que no se pudieron atender por falta de stock = no atendidos / (atendidos + no atendidos)."""
    na = db.scalar(select(func.count(PedidoNoAtendido.id))
                   .where(PedidoNoAtendido.fecha >= desde, PedidoNoAtendido.fecha <= _fin(hasta))) or 0
    ok = db.scalar(select(func.count(Venta.id))
                   .where(Venta.estado == "completada", Venta.fecha >= desde, Venta.fecha <= _fin(hasta))) or 0
    tot = na + ok
    return {"pqs": round(na / tot * 100, 2) if tot else None, "no_atendidos": na, "atendidos": ok}


def tpr(db: Session, desde: datetime, hasta: datetime) -> float | None:
    """Tiempo promedio de reposición en días: recepción − emisión de las órdenes recibidas en el periodo."""
    rows = db.execute(select(OrdenCompra.fecha_emision, OrdenCompra.fecha_recepcion)
                      .where(OrdenCompra.estado == "recibida", OrdenCompra.fecha_recepcion >= desde,
                             OrdenCompra.fecha_recepcion <= _fin(hasta))).all()
    if not rows:
        return None
    return round(sum((r[1] - r[0]).total_seconds() / 86400 for r in rows) / len(rows), 2)


def todos(db: Session, desde: datetime, hasta: datetime) -> dict:
    return {"desde": desde.date().isoformat(), "hasta": hasta.date().isoformat(),
            "tei": tei(db, desde, hasta), **rotacion(db, desde, hasta), **pqs(db, desde, hasta),
            "tpr": tpr(db, desde, hasta)}
