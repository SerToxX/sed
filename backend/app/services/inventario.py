"""Reglas de inventario: movimientos de stock, parámetros de reposición y alertas."""
import math
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import (Alerta, Movimiento, OrdenCompra, OrdenCompraItem, Pronostico, Producto, Proveedor, Venta,
                      VentaItem)


class StockInsuficiente(Exception):
    pass


def mover_stock(db: Session, p: Producto, delta: int, tipo: str, motivo: str | None = None,
                referencia: str | None = None, usuario_id: int | None = None, fecha: datetime | None = None,
                permitir_negativo: bool = False) -> Movimiento:
    nuevo = p.stock_actual + delta
    if nuevo < 0 and not permitir_negativo:
        raise StockInsuficiente(f"Stock insuficiente de {p.sku}: hay {p.stock_actual} y se piden {-delta}")
    p.stock_actual = nuevo
    m = Movimiento(producto=p, tipo=tipo, cantidad=delta, stock_resultante=nuevo, motivo=motivo,
                   referencia=referencia, usuario_id=usuario_id, fecha=fecha or datetime.now())
    db.add(m)
    return m


def demanda_bulk(db: Session, dias: int = 90, hasta: datetime | None = None) -> dict[int, tuple[float, float]]:
    """Media y desviación estándar de la demanda diaria de cada producto en los últimos `dias` días."""
    hasta = hasta or datetime.now()
    desde = (hasta - timedelta(days=dias)).replace(hour=0, minute=0, second=0, microsecond=0)
    dia = func.date(Venta.fecha)
    rows = db.execute(
        select(VentaItem.producto_id, dia, func.sum(VentaItem.cantidad))
        .join(Venta, Venta.id == VentaItem.venta_id)
        .where(Venta.estado == "completada", Venta.fecha >= desde, Venta.fecha <= hasta)
        .group_by(VentaItem.producto_id, dia)).all()
    out: dict[int, tuple[float, float]] = {}
    if not rows:
        return out
    df = pd.DataFrame(rows, columns=["pid", "dia", "u"])
    df["dia"] = pd.to_datetime(df["dia"])
    idx = pd.date_range(desde.date(), hasta.date(), freq="D")
    for pid, g in df.groupby("pid"):
        s = g.groupby("dia")["u"].sum().reindex(idx, fill_value=0).astype(float)
        out[int(pid)] = (float(s.mean()), float(s.std(ddof=1)) if len(s) > 1 else 0.0)
    return out


def lead_time(db: Session, p: Producto) -> float:
    """Lead time del proveedor: promedio real de sus últimas recepciones; si no hay, el valor de referencia."""
    if p.proveedor_id:
        rows = db.execute(
            select(OrdenCompra.fecha_emision, OrdenCompra.fecha_recepcion)
            .where(OrdenCompra.proveedor_id == p.proveedor_id, OrdenCompra.estado == "recibida",
                   OrdenCompra.fecha_recepcion.is_not(None))
            .order_by(OrdenCompra.fecha_recepcion.desc()).limit(10)).all()
        dias = [(r[1] - r[0]).total_seconds() / 86400 for r in rows]
        if dias:
            return max(sum(dias) / len(dias), 1.0)
        prov = db.get(Proveedor, p.proveedor_id)
        if prov and prov.lead_time_dias:
            return float(prov.lead_time_dias)
    return 7.0


def demanda_prevista(db: Session, pid: int, dias: int) -> float | None:
    """Suma de la demanda pronosticada para los próximos `dias` días, o None si no hay pronóstico vigente."""
    hoy = datetime.now().date()
    fin = hoy + timedelta(days=max(dias, 1))
    v = db.execute(select(func.sum(Pronostico.demanda_prevista), func.count(Pronostico.id))
                   .where(Pronostico.producto_id == pid, Pronostico.fecha_objetivo > hoy,
                          Pronostico.fecha_objetivo <= fin)).one()
    return float(v[0]) if v[1] else None


def recalcular_reorden(db: Session, p: Producto, stats: tuple[float, float] | None = None) -> None:
    """Punto de reorden = demanda diaria × lead time + stock de seguridad; SS = Z × σ × √lead time."""
    media, sigma = stats if stats is not None else demanda_bulk(db).get(p.id, (0.0, 0.0))
    L = lead_time(db, p)
    prev = demanda_prevista(db, p.id, math.ceil(L))
    d = prev / math.ceil(L) if prev is not None else media
    ss = settings.NIVEL_Z * sigma * math.sqrt(L)
    p.demanda_diaria = round(d, 4)
    p.stock_seguridad = round(ss, 2)
    p.punto_reorden = round(d * L + ss, 2)
    evaluar_alerta(db, p)


def evaluar_alerta(db: Session, p: Producto) -> Alerta | None:
    if p.punto_reorden <= 0 or not p.activo:
        return None
    if p.stock_actual <= p.punto_reorden:
        abierta = db.scalar(select(Alerta).where(Alerta.producto_id == p.id, Alerta.estado == "abierta"))
        if abierta:
            return abierta
        a = Alerta(producto=p, stock=p.stock_actual, punto_reorden=p.punto_reorden)
        db.add(a)
        db.flush()
        return a
    return None


def cerrar_alertas_resueltas(db: Session, p: Producto) -> None:
    if p.stock_actual > p.punto_reorden:
        for a in db.scalars(select(Alerta).where(Alerta.producto_id == p.id, Alerta.estado == "abierta")):
            a.estado = "atendida"


def en_transito(db: Session, pid: int) -> int:
    v = db.scalar(select(func.coalesce(func.sum(OrdenCompraItem.cantidad - OrdenCompraItem.cantidad_recibida), 0))
                  .join(OrdenCompra, OrdenCompra.id == OrdenCompraItem.orden_id)
                  .where(OrdenCompraItem.producto_id == pid, OrdenCompra.estado == "emitida"))
    return int(v or 0)


def sugerencia_compra(db: Session, p: Producto, horizonte: int | None = None) -> dict:
    """Cantidad sugerida = demanda del horizonte + stock de seguridad − stock − unidades en tránsito."""
    h = horizonte or settings.HORIZONTE_DIAS
    prev = demanda_prevista(db, p.id, h)
    fuente = "modelo" if prev is not None else "promedio histórico"
    d_h = prev if prev is not None else p.demanda_diaria * h
    transito = en_transito(db, p.id)
    sugerida = max(0, math.ceil(d_h + p.stock_seguridad - p.stock_actual - transito))
    return {"producto_id": p.id, "sku": p.sku, "nombre": p.nombre, "stock": p.stock_actual,
            "en_transito": transito, "punto_reorden": p.punto_reorden, "stock_seguridad": p.stock_seguridad,
            "demanda_horizonte": round(d_h, 1), "horizonte_dias": h, "sugerida": sugerida, "fuente": fuente,
            "proveedor_id": p.proveedor_id}
