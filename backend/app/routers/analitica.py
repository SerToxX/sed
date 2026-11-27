import csv
import io
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Ajuste, Alerta, ModeloMetrica, Pronostico, Producto, Venta, VentaItem, Canal
from ..security import roles, usuario_actual
from ..services import indicadores, inventario as inv, ml

router = APIRouter(tags=["analítica"])


def _rango(desde: datetime | None, hasta: datetime | None, dias: int = 30):
    hasta = hasta or datetime.now()
    desde = desde or (hasta - timedelta(days=dias - 1)).replace(hour=0, minute=0, second=0, microsecond=0)
    return desde, hasta


@router.get("/estado")
def estado(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    demo = db.get(Ajuste, "datos_demo")
    return {"datos_demo": bool(demo and demo.valor == "1")}


@router.get("/indicadores")
def indicadores_(desde: datetime | None = None, hasta: datetime | None = None, db: Session = Depends(get_db),
                 _=Depends(usuario_actual)):
    desde, hasta = _rango(desde, hasta)
    return indicadores.todos(db, desde, hasta)


@router.get("/dashboard")
def dashboard(dias: int = Query(30, ge=7, le=365), db: Session = Depends(get_db), _=Depends(usuario_actual)):
    desde, hasta = _rango(None, None, dias)
    dia = func.date(Venta.fecha)
    serie = db.execute(select(dia, Canal.nombre, func.sum(Venta.total)).join(Canal, Canal.id == Venta.canal_id)
                       .where(Venta.estado == "completada", Venta.fecha >= desde).group_by(dia, Canal.nombre)
                       .order_by(dia)).all()
    ventas_dia: dict[str, dict] = {}
    for d, canal, tot in serie:
        ventas_dia.setdefault(str(d), {"fecha": str(d)})[canal] = float(tot)
    top = db.execute(select(Producto.nombre, func.sum(VentaItem.cantidad).label("u"))
                     .join(VentaItem, VentaItem.producto_id == Producto.id).join(Venta, Venta.id == VentaItem.venta_id)
                     .where(Venta.estado == "completada", Venta.fecha >= desde).group_by(Producto.nombre)
                     .order_by(func.sum(VentaItem.cantidad).desc()).limit(8)).all()
    por_canal = db.execute(select(Canal.nombre, func.sum(Venta.total), func.count(Venta.id))
                           .join(Venta, Venta.canal_id == Canal.id)
                           .where(Venta.estado == "completada", Venta.fecha >= desde).group_by(Canal.nombre)).all()
    valor = db.scalar(select(func.coalesce(func.sum(Producto.stock_actual * Producto.costo), 0))
                      .where(Producto.activo.is_(True))) or 0
    return {
        "indicadores": indicadores.todos(db, desde, hasta),
        "ventas_por_dia": list(ventas_dia.values()),
        "top_productos": [{"nombre": n, "unidades": int(u)} for n, u in top],
        "por_canal": [{"canal": n, "total": float(t), "ventas": int(c)} for n, t, c in por_canal],
        "valor_inventario": float(valor),
        "productos_activos": db.scalar(select(func.count(Producto.id)).where(Producto.activo.is_(True))),
        "alertas_abiertas": db.scalar(select(func.count(Alerta.id)).where(Alerta.estado == "abierta")),
    }


# ---------- pronósticos
@router.get("/pronosticos/producto/{pid}")
def pronostico_producto(pid: int, db: Session = Depends(get_db), _=Depends(usuario_actual)):
    p = db.get(Producto, pid)
    if not p:
        raise HTTPException(404, "Producto no encontrado")
    hist = db.execute(select(func.date(Venta.fecha), func.sum(VentaItem.cantidad))
                      .join(VentaItem, VentaItem.venta_id == Venta.id)
                      .where(Venta.estado == "completada", VentaItem.producto_id == pid,
                             Venta.fecha >= datetime.now() - timedelta(days=60))
                      .group_by(func.date(Venta.fecha)).order_by(func.date(Venta.fecha))).all()
    fut = db.scalars(select(Pronostico).where(Pronostico.producto_id == pid).order_by(Pronostico.fecha_objetivo)).all()
    return {"producto": p.nombre, "historico": [{"fecha": str(d), "unidades": int(u)} for d, u in hist],
            "pronostico": [{"fecha": str(f.fecha_objetivo), "unidades": round(f.demanda_prevista, 2)} for f in fut]}


@router.get("/pronosticos/metricas")
def metricas(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    ult = db.scalar(select(func.max(ModeloMetrica.fecha)))
    if not ult:
        return {"fecha": None, "modelos": []}
    filas = db.scalars(select(ModeloMetrica).where(ModeloMetrica.fecha == ult)).all()
    return {"fecha": ult, "corte": str(filas[0].corte),
            "modelos": [{"modelo": m.modelo, "mae": round(m.mae, 3), "rmse": round(m.rmse, 3),
                         "mape": round(m.mape, 2) if m.mape is not None else None, "n": m.n} for m in filas]}


@router.get("/pronosticos/reposicion")
def reposicion(horizonte: int = Query(settings.HORIZONTE_DIAS, ge=7, le=120), solo_pendientes: bool = True,
               db: Session = Depends(get_db), _=Depends(usuario_actual)):
    """Qué conviene reponer y cuánto, con la demanda prevista del horizonte."""
    out = [inv.sugerencia_compra(db, p, horizonte) for p in db.scalars(select(Producto).where(Producto.activo.is_(True)))]
    if solo_pendientes:
        out = [o for o in out if o["sugerida"] > 0]
    return sorted(out, key=lambda o: o["sugerida"], reverse=True)


@router.post("/pronosticos/ejecutar")
def ejecutar(db: Session = Depends(get_db), _=Depends(roles())):
    """Entrena, pronostica y recalcula puntos de reorden (el mismo proceso del batch nocturno)."""
    try:
        r = ejecutar_batch(db)
    except ValueError as e:
        raise HTTPException(422, str(e))
    return r


def ejecutar_batch(db: Session) -> dict:
    r = ml.entrenar(db)
    n = ml.pronosticar(db, r.pop("_modelo"))
    stats = inv.demanda_bulk(db)
    for p in db.scalars(select(Producto).where(Producto.activo.is_(True))):
        inv.recalcular_reorden(db, p, stats.get(p.id, (0.0, 0.0)))
    db.commit()
    return {**r, "pronosticos": n}


# ---------- reportes CSV
def _csv(nombre: str, cab: list[str], filas) -> StreamingResponse:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(cab)
    w.writerows(filas)
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{nombre}.csv"'})


@router.get("/reportes/inventario.csv")
def rep_inventario(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    ps = db.scalars(select(Producto).order_by(Producto.nombre)).all()
    return _csv("inventario", ["SKU", "Producto", "Stock", "Costo", "Valor", "Stock de seguridad", "Punto de reorden"],
                [(p.sku, p.nombre, p.stock_actual, float(p.costo), round(p.stock_actual * float(p.costo), 2),
                  p.stock_seguridad, p.punto_reorden) for p in ps])


@router.get("/reportes/ventas.csv")
def rep_ventas(desde: datetime | None = None, hasta: datetime | None = None, db: Session = Depends(get_db),
               _=Depends(roles("ventas"))):
    desde, hasta = _rango(desde, hasta, 30)
    filas = db.execute(select(Venta.fecha, Canal.nombre, Venta.referencia_externa, Producto.sku, Producto.nombre,
                              VentaItem.cantidad, VentaItem.precio_unitario)
                       .join(Canal, Canal.id == Venta.canal_id).join(VentaItem, VentaItem.venta_id == Venta.id)
                       .join(Producto, Producto.id == VentaItem.producto_id)
                       .where(Venta.estado == "completada", Venta.fecha >= desde, Venta.fecha <= hasta)
                       .order_by(Venta.fecha)).all()
    return _csv("ventas", ["Fecha", "Canal", "Referencia", "SKU", "Producto", "Cantidad", "Precio unitario"],
                [(f.isoformat(sep=" ", timespec="minutes"), c, r or "", s, n, q, float(pu)) for f, c, r, s, n, q, pu in filas])


@router.get("/reportes/reposicion.csv")
def rep_reposicion(db: Session = Depends(get_db), _=Depends(usuario_actual)):
    datos = [inv.sugerencia_compra(db, p) for p in db.scalars(select(Producto).where(Producto.activo.is_(True)))]
    datos = [d for d in datos if d["sugerida"] > 0]
    return _csv("reposicion", ["SKU", "Producto", "Stock", "En tránsito", "Punto de reorden", "Demanda prevista",
                               "Horizonte (días)", "Cantidad sugerida", "Fuente"],
                [(d["sku"], d["nombre"], d["stock"], d["en_transito"], d["punto_reorden"], d["demanda_horizonte"],
                  d["horizonte_dias"], d["sugerida"], d["fuente"]) for d in datos])
