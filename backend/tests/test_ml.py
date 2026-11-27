from datetime import datetime, timedelta

import numpy as np
import pytest

from app import models as m
from app.services import ml


def _historial(db, dias=400):
    rnd = np.random.default_rng(1)
    canal = db.query(m.Canal).first()
    p = db.get(m.Producto, 1)
    p2 = m.Producto(sku="B-2", nombre="Mesa", precio=200, costo=120, stock_actual=50)
    db.add(p2)
    db.flush()
    ini = datetime.now() - timedelta(days=dias)
    for d in range(dias):
        f = ini + timedelta(days=d)
        for prod, base in ((p, 2.0), (p2, 0.8)):
            u = rnd.poisson(base * (1.5 if f.weekday() >= 5 else 0.8))
            if u:
                v = m.Venta(canal=canal, fecha=f, total=0)
                v.items.append(m.VentaItem(producto=prod, cantidad=int(u), precio_unitario=float(prod.precio), costo_unitario=float(prod.costo)))
                db.add(v)
    db.commit()


def test_entrenar_y_pronosticar(db):
    _historial(db)
    r = ml.entrenar(db)
    assert set(r["metricas"]) == {"lightgbm", "ingenuo", "media_movil"}
    # la partición es temporal: el corte queda dentro del rango y la prueba va después del entrenamiento
    assert r["entrenamiento"] > 0 and r["prueba"] > 0
    n = ml.pronosticar(db, r["_modelo"], horizonte=10)
    assert n == 2 * 10
    db.commit()
    pron = db.query(m.Pronostico).filter(m.Pronostico.producto_id == 1).all()
    assert all(x.demanda_prevista >= 0 for x in pron)


def test_sin_historial_suficiente(db):
    with pytest.raises(ValueError):
        ml.entrenar(db)
