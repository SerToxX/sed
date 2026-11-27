"""Datos de DEMOSTRACIÓN. Sirven para probar que el sistema, los conectores y el modelo funcionan.
Nunca deben usarse para los resultados de la investigación: se marcan en la base y la interfaz lo avisa."""
import math
import random
from datetime import datetime, timedelta

from sqlalchemy import select

from . import models as m
from .security import hash_password
from .services import compras as svc_compras
from .services import inventario as inv
from .services import ventas as svc_ventas

CATALOGO = [
    ("Dormitorio", [("Cama 2 plazas", 780, 2.2), ("Cama 1.5 plazas", 620, 1.8), ("Velador", 120, 3.0),
                    ("Cómoda 5 cajones", 540, 1.2), ("Ropero 3 puertas", 890, 0.9), ("Colchón ortopédico", 650, 1.6)]),
    ("Sala", [("Sofá 3 cuerpos", 1450, 0.8), ("Sofá cama", 1100, 0.7), ("Mesa de centro", 280, 1.5),
              ("Rack para TV", 420, 1.6), ("Sillón individual", 560, 0.9), ("Estante librero", 330, 1.1)]),
    ("Comedor", [("Mesa de comedor 6 sillas", 1250, 0.6), ("Silla de comedor", 130, 5.0), ("Juego de comedor 4 sillas", 980, 0.7),
                 ("Vitrina", 760, 0.4), ("Barra de cocina", 480, 0.5)]),
    ("Oficina", [("Escritorio melamina", 380, 2.0), ("Silla ergonómica", 450, 1.9), ("Archivador metálico", 310, 0.8),
                 ("Escritorio en L", 620, 0.9), ("Silla de visita", 150, 2.6), ("Mesa de reuniones", 940, 0.3)]),
    ("Exterior", [("Juego de terraza", 890, 0.5), ("Hamaca", 160, 0.9), ("Banca de jardín", 340, 0.4), ("Reposera", 210, 1.0)]),
]
PROVEEDORES = [("Maderera Andina SAC", 5), ("Muebles del Sur EIRL", 9), ("Importadora Hogar Perú", 14), ("Colchones Lima SAC", 6)]
NOMBRES = ["Ana", "Luis", "María", "Carlos", "Rosa", "Jorge", "Lucía", "Pedro", "Elena", "Raúl", "Sofía", "Miguel"]
APELLIDOS = ["Quispe", "Flores", "Rojas", "Huamán", "Torres", "Mendoza", "Castillo", "Vargas", "Rivera", "Salazar"]


def _estacional(f: datetime) -> float:
    mes = {1: 0.9, 2: 0.85, 3: 0.95, 4: 0.95, 5: 1.1, 6: 1.0, 7: 1.15, 8: 1.0, 9: 0.95, 10: 1.0, 11: 1.25, 12: 1.4}[f.month]
    dow = [0.8, 0.85, 0.9, 1.0, 1.15, 1.45, 1.2][f.weekday()]  # lunes … domingo
    return mes * dow


def sembrar(db, dias: int = 730, catalogo: list | None = None, fin: datetime | None = None):
    if db.scalar(select(m.Producto.id).limit(1)):
        raise SystemExit("La base ya tiene productos; seed-demo solo corre sobre una base vacía.")
    catalogo = catalogo if catalogo is not None else CATALOGO
    rnd = random.Random(7)
    web = db.scalar(select(m.Canal).where(m.Canal.nombre == "Sedia"))
    fis = db.scalar(select(m.Canal).where(m.Canal.nombre == "Tienda física"))
    if not web or not fis:
        raise SystemExit("Ejecuta primero:  python -m app.cli init")

    provs = []
    for n, lt in PROVEEDORES:
        p = m.Proveedor(nombre=n, lead_time_dias=lt, ruc=f"20{rnd.randint(10**8, 10**9 - 1)}")
        db.add(p)
        provs.append(p)
    prods = []
    for cat_n, items in catalogo:
        cat = m.Categoria(nombre=cat_n)
        db.add(cat)
        for k, (n, precio, base) in enumerate(items, 1):
            p = m.Producto(sku=f"{cat_n[:3].upper()}-{len(prods) + 1:03d}", nombre=n, categoria=cat,
                           proveedor=provs[len(prods) % len(provs)], precio=precio, costo=round(precio * 0.62, 2),
                           codigo_externo=f"sedia-{len(prods) + 101}")
            db.add(p)
            prods.append((p, base))
    clientes = []
    for i in range(60):
        c = m.Cliente(nombre=f"{rnd.choice(NOMBRES)} {rnd.choice(APELLIDOS)}", documento=f"{rnd.randint(10**7, 10**8 - 1)}")
        db.add(c)
        clientes.append(c)
    for rol, nom in (("administrador", "Admin demo"), ("almacen", "Almacén demo"), ("ventas", "Ventas demo")):
        db.add(m.Usuario(nombre=nom, email=f"{rol}@demo.local", password_hash=hash_password("demo12345"), rol=rol))
    db.add(m.Ajuste(clave="datos_demo", valor="1"))
    db.flush()

    fin = fin or datetime.now()
    inicio = (fin - timedelta(days=dias)).replace(hour=0, minute=0, second=0, microsecond=0)
    for p, base in prods:  # stock inicial
        inv.mover_stock(db, p, int(base * 40) + 5, "entrada", motivo="Stock inicial", fecha=inicio)
    pend: dict[int, tuple[datetime, m.OrdenCompra]] = {}  # producto -> (llegada, orden)
    recepciones: list[tuple[datetime, m.OrdenCompra]] = []

    for d in range(dias):
        hoy = inicio + timedelta(days=d)
        # llegan órdenes
        for pid, (llega, o) in list(pend.items()):
            if llega <= hoy:
                svc_compras.recibir_orden(db, o, fecha=llega.replace(hour=10), recalcular=False)
                del pend[pid]
        tendencia = 1 + 0.25 * d / dias
        canal_items: dict[int, list] = {web.id: [], fis.id: []}
        for p, base in prods:
            dem = rnd.choices(range(0, 12), weights=None)[0] * 0  # placeholder para mantener determinismo
            lam = base * 0.55 * _estacional(hoy) * tendencia
            L = math.exp(-lam)
            k, pr = 0, 1.0
            while pr > L:  # Poisson
                k += 1
                pr *= rnd.random()
            dem = k - 1
            if dem <= 0:
                continue
            vendible = min(dem, max(p.stock_actual, 0))
            if dem > vendible:
                svc_ventas.registrar_no_atendidos(db, None, [(p, dem - vendible)], "Stock insuficiente (demo)", hoy.replace(hour=15))
            for _ in range(vendible):
                canal_items[web.id if rnd.random() < 0.55 else fis.id].append(p)
        for canal_id, lista in canal_items.items():
            rnd.shuffle(lista)
            while lista:
                n = min(rnd.choice([1, 1, 1, 2, 3]), len(lista))
                grupo, lista = lista[:n], lista[n:]
                cuenta: dict[int, list] = {}
                for p in grupo:
                    cuenta.setdefault(p.id, [p, 0])[1] += 1
                fecha = hoy.replace(hour=rnd.randint(9, 20), minute=rnd.randint(0, 59))
                canal = web if canal_id == web.id else fis
                svc_ventas.registrar_venta(db, canal, [(p, c, None) for p, c in cuenta.values()],
                                           rnd.choice(clientes) if rnd.random() < 0.7 else None, fecha=fecha,
                                           referencia=f"D{d:04d}-{rnd.randint(1000, 9999)}" if canal.tipo == "web" else None,
                                           recalcular=False)
        # política de compra simple del simulador
        if d % 3 == 0:
            for (p, base), prov in ((pb, pb[0].proveedor) for pb in prods):
                if p.id in pend:
                    continue
                lt = prov.lead_time_dias
                if p.stock_actual <= base * 0.55 * (lt + 4) * 1.1:
                    llegada = hoy + timedelta(days=max(2, int(rnd.gauss(lt, 1.5))))
                    o = svc_compras.crear_orden(db, prov.id, [(p, int(base * 28) + 3, None)], fecha=hoy.replace(hour=9))
                    pend[p.id] = (llegada, o)
        if d % 60 == 0:
            db.flush()

    # conteos físicos recientes con pequeñas diferencias, para mostrar el TEI
    for p, _ in prods:
        fis_n = max(p.stock_actual + rnd.choice([0, 0, 0, 0, -1, 1, -2]), 0)
        db.add(m.ConteoFisico(producto=p, cantidad_sistema=p.stock_actual, cantidad_fisica=fis_n,
                              fecha=fin - timedelta(days=rnd.randint(0, 6))))
    db.flush()
    stats = inv.demanda_bulk(db)
    for p, _ in prods:
        inv.recalcular_reorden(db, p, stats.get(p.id, (0.0, 0.0)))
    db.commit()
    print(f"Datos de demostración listos: {len(prods)} productos, {dias} días de ventas.")
    print("Usuarios demo: administrador@demo.local, almacen@demo.local, ventas@demo.local  (clave: demo12345)")
