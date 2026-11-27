import os
import tempfile

_dir = tempfile.mkdtemp()
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_dir}/test.db")
os.environ["SEDIA_API_KEY"] = "clave-prueba"
os.environ["MODEL_DIR"] = _dir

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import models as m
from app.db import Base, SessionLocal, engine
from app.main import app
from app.security import hash_password


@pytest.fixture()
def db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    s = SessionLocal()
    s.add_all([m.Canal(nombre="Sedia", tipo="web"), m.Canal(nombre="Tienda física", tipo="fisico")])
    for rol in ("administrador", "almacen", "ventas"):
        s.add(m.Usuario(nombre=rol, email=f"{rol}@t.pe", password_hash=hash_password("clave12345"), rol=rol))
    prov = m.Proveedor(nombre="Prov", lead_time_dias=5)
    s.add(prov)
    s.add(m.Producto(sku="A-1", codigo_externo="sedia-1", nombre="Silla", proveedor=prov, precio=100, costo=60, stock_actual=10))
    s.commit()
    yield s
    s.close()


@pytest.fixture()
def client(db):
    return TestClient(app)


def token(client, rol):
    r = client.post("/api/auth/login", json={"email": f"{rol}@t.pe", "password": "clave12345"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}
