from datetime import datetime, timedelta

from sqlalchemy import select

from app import models as m
from app.services import indicadores, inventario as inv
from .conftest import token

SEDIA = {"X-API-Key": "clave-prueba"}


def test_login_y_roles(client):
    assert client.post("/api/auth/login", json={"email": "ventas@t.pe", "password": "mala"}).status_code == 401
    assert client.get("/api/productos").status_code == 401
    v = token(client, "ventas")
    assert client.get("/api/productos", headers=v).status_code == 200
    # ventas no puede crear productos ni ver compras
    body = {"sku": "B", "nombre": "Mesa", "precio": 1, "costo": 1}
    assert client.post("/api/productos", json=body, headers=v).status_code == 403
    assert client.get("/api/compras", headers=v).status_code == 403
    assert client.post("/api/productos", json=body, headers=token(client, "almacen")).status_code == 201


def test_venta_descuenta_stock_y_kardex(client, db):
    h = token(client, "ventas")
    r = client.post("/api/ventas", json={"canal_id": 2, "items": [{"producto_id": 1, "cantidad": 3}]}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["total"] == 300
    assert db.get(m.Producto, 1).stock_actual == 7
    k = client.get("/api/productos/1/kardex", headers=h).json()
    assert k[0]["cantidad"] == -3 and k[0]["stock_resultante"] == 7


def test_venta_sin_stock_se_rechaza_y_cuenta_para_pqs(client, db):
    h = token(client, "ventas")
    r = client.post("/api/ventas", json={"canal_id": 2, "items": [{"producto_id": 1, "cantidad": 15}]}, headers=h)
    assert r.status_code == 409
    assert db.get(m.Producto, 1).stock_actual == 10  # no se descontó nada
    na = db.scalars(select(m.PedidoNoAtendido)).all()
    assert len(na) == 1 and na[0].cantidad == 5
    ind = indicadores.pqs(db, datetime.now() - timedelta(days=1), datetime.now())
    assert ind["pqs"] == 100.0


def test_ingesta_sedia_es_idempotente_y_exige_clave(client, db):
    pedido = {"referencia": "SED-1001", "items": [{"codigo_externo": "sedia-1", "cantidad": 2, "precio_unitario": 95}],
              "cliente": {"nombre": "Ana Quispe", "documento": "12345678"}}
    assert client.post("/api/ingest/sedia/pedidos", json=pedido).status_code == 401
    r1 = client.post("/api/ingest/sedia/pedidos", json=pedido, headers=SEDIA)
    r2 = client.post("/api/ingest/sedia/pedidos", json=pedido, headers=SEDIA)
    assert r1.json()["creada"] is True and r2.json()["creada"] is False
    assert db.get(m.Producto, 1).stock_actual == 8  # una sola vez
    assert db.scalars(select(m.Cliente)).all()[0].documento == "12345678"
    malo = {"referencia": "X", "items": [{"codigo_externo": "no-existe", "cantidad": 1}]}
    assert client.post("/api/ingest/sedia/pedidos", json=malo, headers=SEDIA).status_code == 422


def test_pedido_sedia_ya_cobrado_puede_dejar_stock_negativo(client, db):
    p = {"referencia": "SED-2", "items": [{"codigo_externo": "sedia-1", "cantidad": 12}]}
    assert client.post("/api/ingest/sedia/pedidos", json=p, headers=SEDIA).status_code == 201
    assert db.get(m.Producto, 1).stock_actual == -2


def test_compra_recepcion_y_tpr(client, db):
    h = token(client, "almacen")
    o = client.post("/api/compras", json={"proveedor_id": 1, "items": [{"producto_id": 1, "cantidad": 20}]}, headers=h).json()
    orden = db.get(m.OrdenCompra, o["id"])
    orden.fecha_emision = datetime.now() - timedelta(days=4)
    db.commit()
    r = client.post(f"/api/compras/{o['id']}/recepcion", json={}, headers=h)
    assert r.status_code == 200 and r.json()["estado"] == "recibida"
    assert db.get(m.Producto, 1).stock_actual == 30
    assert client.post(f"/api/compras/{o['id']}/recepcion", json={}, headers=h).status_code == 409
    tpr = indicadores.tpr(db, datetime.now() - timedelta(days=1), datetime.now())
    assert 3.9 <= tpr <= 4.1


def test_punto_de_reorden_y_alerta(db):
    p = db.get(m.Producto, 1)
    p.stock_actual = 100
    ahora = datetime.now()
    # demanda alterna 2 y 4 unidades durante 30 días
    for d in range(30):
        c = db.scalars(select(m.Canal)).first()
        v = m.Venta(canal=c, fecha=ahora - timedelta(days=d + 1), total=0)
        v.items.append(m.VentaItem(producto=p, cantidad=2 if d % 2 else 4, precio_unitario=100, costo_unitario=60))
        db.add(v)
    db.flush()
    media, sigma = inv.demanda_bulk(db)[p.id]
    L = inv.lead_time(db, p)
    inv.recalcular_reorden(db, p, (media, sigma))
    esperado = media * L + 1.65 * sigma * L ** 0.5
    assert abs(p.punto_reorden - esperado) < 0.1
    assert not db.scalars(select(m.Alerta)).all()  # stock 100 > punto de reorden
    p.stock_actual = 5
    inv.recalcular_reorden(db, p, (media, sigma))
    assert len(db.scalars(select(m.Alerta).where(m.Alerta.estado == "abierta")).all()) == 1


def test_conteo_ajusta_stock_y_calcula_tei(client, db):
    h = token(client, "almacen")
    client.post("/api/conteos", json={"producto_id": 1, "cantidad_fisica": 8}, headers=h)
    assert db.get(m.Producto, 1).stock_actual == 8
    tei = indicadores.tei(db, datetime.now() - timedelta(days=1), datetime.now())
    assert tei == 100.0  # min(10, 8) / 8
    db.add(m.ConteoFisico(producto_id=1, cantidad_sistema=5, cantidad_fisica=10))
    db.commit()
    assert indicadores.tei(db, datetime.now() - timedelta(days=1), datetime.now()) == round((8 + 5) / 18 * 100, 2)


def test_dashboard_y_reportes(client, db):
    h = token(client, "administrador")
    client.post("/api/ventas", json={"canal_id": 2, "items": [{"producto_id": 1, "cantidad": 1}]}, headers=h)
    d = client.get("/api/dashboard", headers=h)
    assert d.status_code == 200 and d.json()["por_canal"][0]["ventas"] == 1
    csv = client.get("/api/reportes/inventario.csv", headers=h)
    assert csv.status_code == 200 and "A-1" in csv.text
