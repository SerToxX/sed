from datetime import datetime

from sqlalchemy.orm import Session

from ..models import OrdenCompra, OrdenCompraItem, Producto
from . import inventario as inv


def crear_orden(db: Session, proveedor_id: int, lineas: list[tuple[Producto, int, float | None]],
                usuario_id: int | None = None, fecha: datetime | None = None) -> OrdenCompra:
    o = OrdenCompra(proveedor_id=proveedor_id, usuario_id=usuario_id, fecha_emision=fecha or datetime.now())
    total = 0.0
    for p, c, costo in lineas:
        if c <= 0:
            raise ValueError("La cantidad debe ser mayor que cero")
        cu = float(costo if costo is not None else p.costo)
        o.items.append(OrdenCompraItem(producto=p, cantidad=c, costo_unitario=cu))
        total += cu * c
    o.total = round(total, 2)
    db.add(o)
    db.flush()
    return o


def recibir_orden(db: Session, o: OrdenCompra, recibido: dict[int, int] | None = None,
                  usuario_id: int | None = None, fecha: datetime | None = None, recalcular: bool = True) -> OrdenCompra:
    """Registra la llegada de la mercadería. `recibido` indica unidades por producto; por defecto, todo lo pendiente."""
    if o.estado != "emitida":
        raise ValueError("Solo se pueden recepcionar órdenes emitidas")
    fecha = fecha or datetime.now()
    for it in o.items:
        c = (recibido or {}).get(it.producto_id, it.cantidad - it.cantidad_recibida)
        if c < 0:
            raise ValueError("La cantidad recibida no puede ser negativa")
        if c:
            it.cantidad_recibida += c
            inv.mover_stock(db, it.producto, c, "entrada", motivo="Recepción de compra",
                            referencia=f"OC-{o.id}", usuario_id=usuario_id, fecha=fecha)
    o.fecha_recepcion = fecha
    o.estado = "recibida"
    if recalcular:
        stats = inv.demanda_bulk(db)
        for p in {it.producto for it in o.items}:
            inv.recalcular_reorden(db, p, stats.get(p.id, (0.0, 0.0)))
            inv.cerrar_alertas_resueltas(db, p)
    return o
