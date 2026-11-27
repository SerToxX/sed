"""Comandos de administración:  python -m app.cli <comando>

  init                  crea las tablas y los canales (Sedia y Tienda física)
  crear-admin           crea el usuario administrador
  importar-ventas CSV   carga ventas históricas reales (no modifica el stock actual)
  batch                 proceso nocturno: entrena, pronostica y recalcula puntos de reorden
  seed-demo             genera datos de DEMOSTRACIÓN para probar el sistema (no usar en resultados)
  purgar-demo           borra los datos de demostración antes de cargar los reales
"""
import argparse
import csv
import getpass
import sys
from collections import defaultdict
from datetime import datetime

from sqlalchemy import delete, select

from . import models as m
from .db import Base, SessionLocal, engine
from .security import hash_password
from .services import inventario as inv
from .services import ventas as svc_ventas


def init(db):
    Base.metadata.create_all(engine)
    for nombre, tipo in (("Sedia", "web"), ("Tienda física", "fisico")):
        if not db.scalar(select(m.Canal).where(m.Canal.nombre == nombre)):
            db.add(m.Canal(nombre=nombre, tipo=tipo))
    db.commit()
    print("Tablas y canales listos.")


def crear_admin(db, a):
    email = a.email.strip().lower()
    if db.scalar(select(m.Usuario).where(m.Usuario.email == email)):
        sys.exit("Ya existe un usuario con ese correo.")
    pw = a.password or getpass.getpass("Contraseña (mínimo 8 caracteres): ")
    if len(pw) < 8:
        sys.exit("La contraseña debe tener al menos 8 caracteres.")
    db.add(m.Usuario(nombre=a.nombre, email=email, password_hash=hash_password(pw), rol="administrador"))
    db.commit()
    print("Administrador creado.")


def importar_ventas(db, a):
    """CSV con columnas: fecha, canal, sku, cantidad, precio, referencia, cliente_documento, cliente_nombre."""
    canales = {c.nombre.lower(): c for c in db.scalars(select(m.Canal))}
    productos = {p.sku: p for p in db.scalars(select(m.Producto))}
    grupos: dict[tuple, list] = defaultdict(list)
    with open(a.archivo, newline="", encoding="utf-8-sig") as f:
        for n, r in enumerate(csv.DictReader(f), start=2):
            canal = canales.get((r.get("canal") or "").strip().lower())
            prod = productos.get((r.get("sku") or "").strip())
            if not canal or not prod:
                sys.exit(f"Línea {n}: canal o SKU desconocido ({r.get('canal')!r}, {r.get('sku')!r}).")
            fecha = datetime.fromisoformat(r["fecha"].strip())
            ref = (r.get("referencia") or "").strip() or f"IMP-{n}"
            grupos[(canal.id, ref, fecha)].append((prod, int(r["cantidad"]),
                                                   float(r["precio"]) if r.get("precio") else None,
                                                   (r.get("cliente_documento") or "").strip(),
                                                   (r.get("cliente_nombre") or "").strip()))
    creadas = omitidas = 0
    for (canal_id, ref, fecha), lineas in sorted(grupos.items(), key=lambda kv: kv[0][2]):
        canal = db.get(m.Canal, canal_id)
        cliente = None
        doc, nom = lineas[0][3], lineas[0][4]
        if doc:
            cliente = db.scalar(select(m.Cliente).where(m.Cliente.documento == doc))
            if not cliente:
                cliente = m.Cliente(nombre=nom or doc, documento=doc)
                db.add(cliente)
                db.flush()
        _, creada = svc_ventas.registrar_venta(db, canal, [(p, c, pr) for p, c, pr, _, _ in lineas], cliente,
                                               fecha=fecha, referencia=ref, ya_cobrada=True, recalcular=False,
                                               afectar_stock=False)
        creadas += creada
        omitidas += not creada
    db.commit()
    print(f"Ventas cargadas: {creadas}. Ya existentes (omitidas): {omitidas}.")


def batch(db):
    from .routers.analitica import ejecutar_batch
    try:
        r = ejecutar_batch(db)
    except ValueError as e:
        print(f"Batch omitido: {e}")
        return
    print(f"Modelo evaluado con corte {r['corte']}: " + ", ".join(
        f"{k} MAE={v['mae']:.3f}" for k, v in r["metricas"].items()) + f". Pronósticos: {r['pronosticos']}.")


def purgar_demo(db):
    flag = db.get(m.Ajuste, "datos_demo")
    if not flag or flag.valor != "1":
        sys.exit("No hay datos de demostración marcados; no se borra nada.")
    for t in (m.Pronostico, m.ModeloMetrica, m.Alerta, m.PedidoNoAtendido, m.ConteoFisico, m.OrdenCompraItem,
              m.OrdenCompra, m.VentaItem, m.Venta, m.Movimiento, m.Cliente, m.Producto, m.Proveedor, m.Categoria):
        db.execute(delete(t))
    db.execute(delete(m.Usuario).where(m.Usuario.email.like("%@demo.local")))
    flag.valor = "0"
    db.commit()
    print("Datos de demostración eliminados. Ya puedes cargar los reales.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("init")
    c = sp.add_parser("crear-admin")
    c.add_argument("--nombre", required=True)
    c.add_argument("--email", required=True)
    c.add_argument("--password")
    i = sp.add_parser("importar-ventas")
    i.add_argument("archivo")
    sp.add_parser("batch")
    d = sp.add_parser("seed-demo")
    d.add_argument("--dias", type=int, default=730)
    sp.add_parser("purgar-demo")
    a = ap.parse_args()
    db = SessionLocal()
    try:
        if a.cmd == "init":
            init(db)
        elif a.cmd == "crear-admin":
            crear_admin(db, a)
        elif a.cmd == "importar-ventas":
            importar_ventas(db, a)
            batch(db)
        elif a.cmd == "batch":
            batch(db)
        elif a.cmd == "seed-demo":
            from .demo import sembrar
            sembrar(db, a.dias)
        elif a.cmd == "purgar-demo":
            purgar_demo(db)
    finally:
        db.close()


if __name__ == "__main__":
    main()
