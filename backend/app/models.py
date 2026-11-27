from datetime import date, datetime

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Integer, Numeric, String, Text,
                        UniqueConstraint, Index)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def now():
    return datetime.now()


class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(120))
    rol: Mapped[str] = mapped_column(String(20))  # administrador | almacen | ventas
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Ajuste(Base):
    """Pares clave-valor del sistema (por ejemplo, la marca de datos de demostración)."""
    __tablename__ = "ajuste"
    clave: Mapped[str] = mapped_column(String(60), primary_key=True)
    valor: Mapped[str] = mapped_column(String(255))


class Categoria(Base):
    __tablename__ = "categoria"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(100), unique=True)


class Proveedor(Base):
    __tablename__ = "proveedor"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(160))
    ruc: Mapped[str | None] = mapped_column(String(20))
    contacto: Mapped[str | None] = mapped_column(String(120))
    telefono: Mapped[str | None] = mapped_column(String(40))
    email: Mapped[str | None] = mapped_column(String(160))
    lead_time_dias: Mapped[float] = mapped_column(Float, default=7)  # valor de referencia; se corrige con recepciones reales
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Producto(Base):
    __tablename__ = "producto"
    id: Mapped[int] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(String(60), unique=True, index=True)
    codigo_externo: Mapped[str | None] = mapped_column(String(80), unique=True)  # id del producto en Sedia
    nombre: Mapped[str] = mapped_column(String(200))
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categoria.id"))
    proveedor_id: Mapped[int | None] = mapped_column(ForeignKey("proveedor.id"))
    precio: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    costo: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    stock_actual: Mapped[int] = mapped_column(Integer, default=0)
    stock_seguridad: Mapped[float] = mapped_column(Float, default=0)
    punto_reorden: Mapped[float] = mapped_column(Float, default=0)
    demanda_diaria: Mapped[float] = mapped_column(Float, default=0)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    categoria = relationship("Categoria")
    proveedor = relationship("Proveedor")


class Cliente(Base):
    __tablename__ = "cliente"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(160))
    documento: Mapped[str | None] = mapped_column(String(20), index=True)
    email: Mapped[str | None] = mapped_column(String(160))
    telefono: Mapped[str | None] = mapped_column(String(40))
    creado: Mapped[datetime] = mapped_column(DateTime, default=now)


class Canal(Base):
    __tablename__ = "canal"
    id: Mapped[int] = mapped_column(primary_key=True)
    nombre: Mapped[str] = mapped_column(String(60), unique=True)  # Sedia | Tienda física
    tipo: Mapped[str] = mapped_column(String(20))  # web | fisico


class Venta(Base):
    __tablename__ = "venta"
    __table_args__ = (UniqueConstraint("canal_id", "referencia_externa", name="uq_venta_canal_ref"),
                      Index("ix_venta_fecha", "fecha"))
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=now)
    canal_id: Mapped[int] = mapped_column(ForeignKey("canal.id"))
    cliente_id: Mapped[int | None] = mapped_column(ForeignKey("cliente.id"))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    referencia_externa: Mapped[str | None] = mapped_column(String(80))  # número de pedido en Sedia
    total: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    estado: Mapped[str] = mapped_column(String(20), default="completada")  # completada | anulada
    canal = relationship("Canal")
    cliente = relationship("Cliente")
    items = relationship("VentaItem", back_populates="venta", cascade="all, delete-orphan")


class VentaItem(Base):
    __tablename__ = "venta_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    venta_id: Mapped[int] = mapped_column(ForeignKey("venta.id"), index=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"), index=True)
    cantidad: Mapped[int] = mapped_column(Integer)
    precio_unitario: Mapped[float] = mapped_column(Numeric(12, 2))
    costo_unitario: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    venta = relationship("Venta", back_populates="items")
    producto = relationship("Producto")


class PedidoNoAtendido(Base):
    """Demanda que no se pudo cubrir por falta de stock (base del indicador PQS)."""
    __tablename__ = "pedido_no_atendido"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"), index=True)
    canal_id: Mapped[int | None] = mapped_column(ForeignKey("canal.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    motivo: Mapped[str | None] = mapped_column(String(200))
    producto = relationship("Producto")


class Movimiento(Base):
    __tablename__ = "movimiento"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"), index=True)
    tipo: Mapped[str] = mapped_column(String(20))  # entrada | salida | ajuste
    cantidad: Mapped[int] = mapped_column(Integer)  # con signo: + entra, - sale
    stock_resultante: Mapped[int] = mapped_column(Integer)
    motivo: Mapped[str | None] = mapped_column(String(200))
    referencia: Mapped[str | None] = mapped_column(String(80))
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    producto = relationship("Producto")


class ConteoFisico(Base):
    __tablename__ = "conteo_fisico"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"), index=True)
    cantidad_sistema: Mapped[int] = mapped_column(Integer)
    cantidad_fisica: Mapped[int] = mapped_column(Integer)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    producto = relationship("Producto")


class OrdenCompra(Base):
    __tablename__ = "orden_compra"
    id: Mapped[int] = mapped_column(primary_key=True)
    proveedor_id: Mapped[int] = mapped_column(ForeignKey("proveedor.id"))
    fecha_emision: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    fecha_recepcion: Mapped[datetime | None] = mapped_column(DateTime)
    estado: Mapped[str] = mapped_column(String(20), default="emitida")  # emitida | recibida | cancelada
    total: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    proveedor = relationship("Proveedor")
    items = relationship("OrdenCompraItem", back_populates="orden", cascade="all, delete-orphan")


class OrdenCompraItem(Base):
    __tablename__ = "orden_compra_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    orden_id: Mapped[int] = mapped_column(ForeignKey("orden_compra.id"), index=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"))
    cantidad: Mapped[int] = mapped_column(Integer)
    costo_unitario: Mapped[float] = mapped_column(Numeric(12, 2), default=0)
    cantidad_recibida: Mapped[int] = mapped_column(Integer, default=0)
    orden = relationship("OrdenCompra", back_populates="items")
    producto = relationship("Producto")


class Alerta(Base):
    __tablename__ = "alerta"
    id: Mapped[int] = mapped_column(primary_key=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"), index=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=now)
    stock: Mapped[int] = mapped_column(Integer)
    punto_reorden: Mapped[float] = mapped_column(Float)
    estado: Mapped[str] = mapped_column(String(20), default="abierta")  # abierta | atendida
    producto = relationship("Producto")


class Pronostico(Base):
    __tablename__ = "pronostico"
    __table_args__ = (Index("ix_pron_prod_fecha", "producto_id", "fecha_objetivo"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    producto_id: Mapped[int] = mapped_column(ForeignKey("producto.id"))
    generado: Mapped[datetime] = mapped_column(DateTime, default=now)
    fecha_objetivo: Mapped[date] = mapped_column(Date)
    demanda_prevista: Mapped[float] = mapped_column(Float)
    producto = relationship("Producto")


class ModeloMetrica(Base):
    __tablename__ = "modelo_metrica"
    id: Mapped[int] = mapped_column(primary_key=True)
    fecha: Mapped[datetime] = mapped_column(DateTime, default=now)
    modelo: Mapped[str] = mapped_column(String(40))  # lightgbm | ingenuo | media_movil
    mae: Mapped[float] = mapped_column(Float)
    rmse: Mapped[float] = mapped_column(Float)
    mape: Mapped[float | None] = mapped_column(Float)
    n: Mapped[int] = mapped_column(Integer)
    corte: Mapped[date] = mapped_column(Date)  # inicio del periodo de prueba
