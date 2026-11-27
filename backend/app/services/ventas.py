from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Canal, Cliente, PedidoNoAtendido, Producto, Venta, VentaItem
from . import inventario as inv


def faltantes(items: list[tuple[Producto, int, float | None]]) -> list[tuple[Producto, int]]:
    """Unidades que faltan por producto (acumulando líneas repetidas)."""
    pedido: dict[int, list] = {}
    for p, c, _ in items:
        pedido.setdefault(p.id, [p, 0])[1] += c
    return [(p, c - max(p.stock_actual, 0)) for p, c in pedido.values() if c > p.stock_actual]


def registrar_no_atendidos(db: Session, canal_id: int | None, faltas: list[tuple[Producto, int]],
                           motivo: str, fecha: datetime | None = None) -> None:
    for p, f in faltas:
        db.add(PedidoNoAtendido(producto=p, canal_id=canal_id, cantidad=f, motivo=motivo, fecha=fecha or datetime.now()))


def registrar_venta(db: Session, canal: Canal, items: list[tuple[Producto, int, float | None]],
                    cliente: Cliente | None = None, fecha: datetime | None = None, referencia: str | None = None,
                    usuario_id: int | None = None, ya_cobrada: bool = False, recalcular: bool = True,
                    afectar_stock: bool = True) -> tuple[Venta, bool]:
    """Registra una venta y descuenta el stock. Devuelve (venta, creada).

    ya_cobrada=True se usa para pedidos de Sedia: el cliente ya pagó, así que la venta se registra completa
    aunque el stock del sistema sea menor (el stock puede quedar negativo y eso se revisa con un conteo).
    La venta se identifica por (canal, referencia): reenviar el mismo pedido no lo duplica.
    afectar_stock=False sirve para cargar historial: la venta cuenta para la demanda, pero no mueve el stock actual.
    """
    if referencia:
        previa = db.scalar(select(Venta).where(Venta.canal_id == canal.id, Venta.referencia_externa == referencia))
        if previa:
            return previa, False
    if not items:
        raise ValueError("La venta no tiene productos")
    fecha = fecha or datetime.now()
    v = Venta(canal=canal, cliente=cliente, fecha=fecha, referencia_externa=referencia, usuario_id=usuario_id)
    total = 0.0
    for p, c, precio in items:
        if c <= 0:
            raise ValueError("La cantidad debe ser mayor que cero")
        pu = float(precio if precio is not None else p.precio)
        v.items.append(VentaItem(producto=p, cantidad=c, precio_unitario=pu, costo_unitario=float(p.costo)))
        total += pu * c
    v.total = round(total, 2)
    db.add(v)
    db.flush()
    for it in (v.items if afectar_stock else []):
        inv.mover_stock(db, it.producto, -it.cantidad, "salida", motivo=f"Venta {canal.nombre}",
                        referencia=f"VTA-{v.id}", usuario_id=usuario_id, fecha=fecha, permitir_negativo=ya_cobrada)
    if recalcular:
        stats = inv.demanda_bulk(db)
        for p in {it.producto for it in v.items}:
            inv.recalcular_reorden(db, p, stats.get(p.id, (0.0, 0.0)))
    return v, True
