from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginIn(BaseModel):
    email: str
    password: str


class UsuarioIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=160)
    password: str = Field(min_length=8, max_length=72)
    rol: str

    @field_validator("rol")
    @classmethod
    def _rol(cls, v):
        if v not in ("administrador", "almacen", "ventas"):
            raise ValueError("Rol inválido")
        return v


class UsuarioOut(ORM):
    id: int
    nombre: str
    email: str
    rol: str
    activo: bool


class CategoriaIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=100)


class CategoriaOut(ORM):
    id: int
    nombre: str


class ProveedorIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=160)
    ruc: str | None = None
    contacto: str | None = None
    telefono: str | None = None
    email: str | None = None
    lead_time_dias: float = Field(default=7, gt=0, le=365)
    activo: bool = True


class ProveedorOut(ProveedorIn, ORM):
    id: int


class ProductoIn(BaseModel):
    sku: str = Field(min_length=1, max_length=60)
    codigo_externo: str | None = None
    nombre: str = Field(min_length=2, max_length=200)
    categoria_id: int | None = None
    proveedor_id: int | None = None
    precio: float = Field(ge=0)
    costo: float = Field(ge=0)
    activo: bool = True


class ProductoOut(ORM):
    id: int
    sku: str
    codigo_externo: str | None
    nombre: str
    categoria_id: int | None
    proveedor_id: int | None
    precio: float
    costo: float
    stock_actual: int
    stock_seguridad: float
    punto_reorden: float
    demanda_diaria: float
    activo: bool
    categoria_nombre: str | None = None
    proveedor_nombre: str | None = None


class ClienteIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=160)
    documento: str | None = None
    email: str | None = None
    telefono: str | None = None


class ClienteOut(ClienteIn, ORM):
    id: int


class MovimientoIn(BaseModel):
    producto_id: int
    tipo: str  # entrada | salida
    cantidad: int = Field(gt=0)
    motivo: str | None = Field(default=None, max_length=200)

    @field_validator("tipo")
    @classmethod
    def _t(cls, v):
        if v not in ("entrada", "salida"):
            raise ValueError("El tipo debe ser entrada o salida")
        return v


class MovimientoOut(ORM):
    id: int
    fecha: datetime
    producto_id: int
    tipo: str
    cantidad: int
    stock_resultante: int
    motivo: str | None
    referencia: str | None


class ConteoIn(BaseModel):
    producto_id: int
    cantidad_fisica: int = Field(ge=0)
    ajustar: bool = True


class ConteoOut(ORM):
    id: int
    fecha: datetime
    producto_id: int
    cantidad_sistema: int
    cantidad_fisica: int


class ItemIn(BaseModel):
    producto_id: int
    cantidad: int = Field(gt=0)
    precio_unitario: float | None = Field(default=None, ge=0)


class VentaIn(BaseModel):
    canal_id: int
    cliente_id: int | None = None
    items: list[ItemIn] = Field(min_length=1)


class OrdenIn(BaseModel):
    proveedor_id: int
    items: list[ItemIn] = Field(min_length=1)


class RecepcionIn(BaseModel):
    recibido: dict[int, int] | None = None  # producto_id -> unidades; vacío = todo lo pendiente


# ---- integración con Sedia
class SediaClienteIn(BaseModel):
    nombre: str
    documento: str | None = None
    email: str | None = None
    telefono: str | None = None


class SediaItemIn(BaseModel):
    codigo_externo: str | None = None
    sku: str | None = None
    cantidad: int = Field(gt=0)
    precio_unitario: float | None = Field(default=None, ge=0)


class SediaPedidoIn(BaseModel):
    referencia: str = Field(min_length=1, max_length=80)
    fecha: datetime | None = None
    cliente: SediaClienteIn | None = None
    items: list[SediaItemIn] = Field(min_length=1)


class SediaProductoIn(BaseModel):
    codigo_externo: str
    sku: str
    nombre: str
    precio: float = Field(ge=0)
    costo: float | None = Field(default=None, ge=0)
    categoria: str | None = None
    activo: bool = True


class SediaNoAtendidoIn(BaseModel):
    codigo_externo: str | None = None
    sku: str | None = None
    cantidad: int = Field(gt=0)
    fecha: datetime | None = None
    motivo: str | None = "Producto agotado en Sedia"
