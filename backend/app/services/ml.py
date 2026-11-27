"""Predicción de demanda diaria por producto con LightGBM.

Un solo modelo global entrenado con todos los productos. La evaluación usa una partición temporal
(entrenamiento antes del corte, prueba después) y compara contra dos referencias sencillas:
el pronóstico ingenuo (mismo día de la semana anterior) y el promedio móvil de 28 días.
"""
from datetime import date, datetime, timedelta

import numpy as np
import pandas as pd
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import ModeloMetrica, Pronostico, Producto, Venta, VentaItem

FEATURES = ["lag1", "lag7", "lag14", "lag28", "mm7", "mm28", "sd28", "dow", "dom", "mes", "semana",
            "precio", "cat", "pid"]
MIN_DIAS = 60  # historial mínimo por producto para entrar al modelo


def panel_diario(db: Session) -> pd.DataFrame:
    """Unidades vendidas por producto y día, con ceros en los días sin venta, desde la primera venta de cada producto."""
    dia = func.date(Venta.fecha)
    rows = db.execute(select(VentaItem.producto_id, dia, func.sum(VentaItem.cantidad))
                      .join(Venta, Venta.id == VentaItem.venta_id).where(Venta.estado == "completada")
                      .group_by(VentaItem.producto_id, dia)).all()
    if not rows:
        return pd.DataFrame(columns=["pid", "fecha", "unidades"])
    df = pd.DataFrame(rows, columns=["pid", "fecha", "unidades"])
    df["fecha"] = pd.to_datetime(df["fecha"])
    fin = df["fecha"].max()
    partes = []
    for pid, g in df.groupby("pid"):
        idx = pd.date_range(g["fecha"].min(), fin, freq="D")
        s = g.set_index("fecha")["unidades"].reindex(idx, fill_value=0).astype(float)
        if len(s) >= MIN_DIAS:
            partes.append(pd.DataFrame({"pid": pid, "fecha": idx, "unidades": s.values}))
    return pd.concat(partes, ignore_index=True) if partes else pd.DataFrame(columns=["pid", "fecha", "unidades"])


def _atributos(db: Session) -> pd.DataFrame:
    rows = db.execute(select(Producto.id, Producto.precio, Producto.categoria_id)).all()
    return pd.DataFrame([(r[0], float(r[1]), r[2] or 0) for r in rows], columns=["pid", "precio", "cat"])


def _features(df: pd.DataFrame, attrs: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["pid", "fecha"]).reset_index(drop=True)
    g = df.groupby("pid")["unidades"]
    for l in (1, 7, 14, 28):
        df[f"lag{l}"] = g.shift(l)
    prev = g.shift(1)
    gp = prev.groupby(df["pid"])
    df["mm7"] = gp.transform(lambda x: x.rolling(7, min_periods=1).mean())
    df["mm28"] = gp.transform(lambda x: x.rolling(28, min_periods=1).mean())
    df["sd28"] = gp.transform(lambda x: x.rolling(28, min_periods=2).std())
    f = df["fecha"]
    df["dow"], df["dom"], df["mes"] = f.dt.dayofweek, f.dt.day, f.dt.month
    df["semana"] = f.dt.isocalendar().week.astype(int)
    df = df.merge(attrs, on="pid", how="left")
    return df


def _params() -> dict:
    return dict(objective="poisson", learning_rate=0.05, n_estimators=300, num_leaves=15, min_child_samples=20,
                subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=1.0, verbose=-1, random_state=42)


def _metricas(real: np.ndarray, pred: np.ndarray) -> dict:
    err = pred - real
    nz = real > 0
    return {"mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err ** 2))),
            "mape": float(np.mean(np.abs(err[nz]) / real[nz]) * 100) if nz.any() else None, "n": int(len(real))}


def _corte(df: pd.DataFrame, test_dias: int | None) -> pd.Timestamp:
    ini, fin = df["fecha"].min(), df["fecha"].max()
    span = (fin - ini).days + 1
    td = test_dias or (365 if span >= 3 * 365 else max(int(span * 0.2), 14))
    return fin - pd.Timedelta(days=td - 1)


def entrenar(db: Session, test_dias: int | None = None) -> dict:
    """Entrena, evalúa con partición temporal, guarda métricas y deja el modelo final (entrenado con todo) en disco."""
    import lightgbm as lgb
    panel = panel_diario(db)
    if panel.empty or panel["fecha"].nunique() < MIN_DIAS + 28:
        raise ValueError("No hay historial suficiente para entrenar (se requieren al menos 3 meses de ventas).")
    df = _features(panel, _atributos(db)).dropna(subset=["lag28"])
    corte = _corte(df, test_dias)
    tr, te = df[df["fecha"] < corte], df[df["fecha"] >= corte]
    if tr.empty or te.empty:
        raise ValueError("La partición temporal dejó vacío el entrenamiento o la prueba.")

    modelo = lgb.LGBMRegressor(**_params()).fit(tr[FEATURES], tr["unidades"])
    real = te["unidades"].to_numpy()
    res = {
        "lightgbm": _metricas(real, np.clip(modelo.predict(te[FEATURES]), 0, None)),
        "ingenuo": _metricas(real, te["lag7"].to_numpy()),
        "media_movil": _metricas(real, te["mm28"].to_numpy()),
    }
    ahora = datetime.now()
    for nombre, m in res.items():
        db.add(ModeloMetrica(fecha=ahora, modelo=nombre, corte=corte.date(), **m))

    final = lgb.LGBMRegressor(**_params()).fit(df[FEATURES], df["unidades"])
    settings.MODEL_DIR.mkdir(parents=True, exist_ok=True)
    final.booster_.save_model(str(settings.MODEL_DIR / "lightgbm_demanda.txt"))
    db.flush()
    return {"corte": corte.date().isoformat(), "entrenamiento": int(len(tr)), "prueba": int(len(te)), "metricas": res,
            "_modelo": final}


def pronosticar(db: Session, modelo=None, horizonte: int | None = None) -> int:
    """Pronóstico recursivo día a día para los próximos `horizonte` días. Reemplaza el pronóstico anterior."""
    import lightgbm as lgb
    h = horizonte or settings.HORIZONTE_DIAS
    if modelo is None:
        ruta = settings.MODEL_DIR / "lightgbm_demanda.txt"
        if not ruta.exists():
            raise ValueError("No existe un modelo entrenado.")
        booster = lgb.Booster(model_file=str(ruta))
        predecir = lambda X: booster.predict(X)
    else:
        predecir = modelo.predict
    panel = panel_diario(db)
    if panel.empty:
        return 0
    attrs = _atributos(db)
    fin = panel["fecha"].max()
    hist = panel[panel["fecha"] > fin - pd.Timedelta(days=60)].copy()
    pids = hist["pid"].unique()
    salida = []
    for k in range(1, h + 1):
        dia = fin + pd.Timedelta(days=k)
        nuevo = pd.DataFrame({"pid": pids, "fecha": dia, "unidades": np.nan})
        trabajo = _features(pd.concat([hist, nuevo], ignore_index=True), attrs)
        fila = trabajo[trabajo["fecha"] == dia].copy()
        pred = np.clip(predecir(fila[FEATURES]), 0, None)
        hist = pd.concat([hist, pd.DataFrame({"pid": fila["pid"].values, "fecha": dia, "unidades": pred})],
                         ignore_index=True)
        salida += [(int(p), dia.date(), float(v)) for p, v in zip(fila["pid"].values, pred)]
    db.execute(delete(Pronostico))
    ahora = datetime.now()
    # Los pronósticos parten desde el último día con ventas; se guardan solo los días futuros respecto de hoy.
    db.add_all(Pronostico(producto_id=p, fecha_objetivo=f, demanda_prevista=round(v, 4), generado=ahora)
               for p, f, v in salida)
    db.flush()
    return len(salida)
