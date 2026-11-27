"""
Reemplaza los productos de DEMOSTRACION genericos del hub (TESIS/logistica) por el
catalogo REAL de Sedia (leido del dump SQL de produccion en TESIS/), y genera sobre
ESE catalogo real los mismos datos de prueba (ventas/compras/movimientos simulados)
que genera `python -m app.cli seed-demo` -- solo que con nombres/precios/categorias
reales en vez de inventados. Sigue marcado como "datos de demostracion" (Ajuste
datos_demo=1): no hay historial de ventas real de Sedia, se simula igual que antes.

Replica a mano, en Python, las mismas reglas de negocio que usa Sedia para mandar
productos al hub (ver app/Services/Hub/HubProductMapper.php en el repo de Sedia):
  - se ignoran los productos de categorias "solo cotizacion" (Mobilario de Negocio
    y sus subcategorias, id 18 en este dump)
  - un producto sin variantes activas = 1 fila (su propio precio)
  - un producto con variantes activas = 1 fila POR variante activa (su propio
    precio si lo tiene, si no el del producto), con nombre "Producto - Color"
  - precio mostrado = el menor entre precio y old_price (si old_price es un
    descuento valido: > 0 y < precio), igual que Product::getDisplayPriceAttribute

Uso (con el venv del hub activado, parado en esta carpeta):
    python importar_catalogo_real.py            # dry-run: solo imprime el catalogo
    python importar_catalogo_real.py --aplicar   # purga el demo viejo y siembra el real
"""
import re
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(BACKEND))

SQL_DUMP = Path(__file__).resolve().parent.parent / "u663262469_sedia (13).sql"
QUOTE_ONLY_CATEGORY_ID = 18  # 'Mobilario de Negocio' en este dump -- ver Category::QUOTE_ONLY_SLUG en Sedia


# ---------------------------------------------------------------- parser SQL

def _split_top_level(s: str) -> list[str]:
    """Separa por comas que no estan dentro de un string 'entre comillas'."""
    parts, cur, in_str, i = [], "", False, 0
    while i < len(s):
        ch = s[i]
        if in_str:
            if ch == "'" and s[i:i + 2] != "''":
                in_str = False
            elif s[i:i + 2] == "''":
                cur += "''"
                i += 2
                continue
            cur += ch
        elif ch == "'":
            in_str = True
            cur += ch
        elif ch == ",":
            parts.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    parts.append(cur)
    return parts


def _parse_value(raw: str):
    v = raw.strip()
    if v == "NULL":
        return None
    if v.startswith("'") and v.endswith("'"):
        return v[1:-1].replace("''", "'").replace("\\'", "'")
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def parse_insert(sql: str, table: str) -> list[dict]:
    m = re.search(
        rf"INSERT INTO `{table}` \((?P<cols>[^)]*)\) VALUES\s*(?P<body>.*?);\r?\n",
        sql, re.S,
    )
    if not m:
        return []
    cols = [c.strip().strip("`") for c in m.group("cols").split(",")]
    body = m.group("body")

    rows, depth, cur, in_str, i = [], 0, "", False, 0
    while i < len(body):
        ch = body[i]
        if in_str:
            if ch == "'" and body[i:i + 2] != "''":
                in_str = False
            elif body[i:i + 2] == "''":
                cur += "''"
                i += 2
                continue
            cur += ch
        elif ch == "'":
            in_str = True
            cur += ch
        elif ch == "(":
            depth += 1
            if depth > 1:
                cur += ch
        elif ch == ")":
            depth -= 1
            if depth == 0:
                rows.append(cur)
                cur = ""
            else:
                cur += ch
        else:
            if depth >= 1:
                cur += ch
        i += 1

    out = []
    for row in rows:
        fields = [_parse_value(f) for f in _split_top_level(row)]
        out.append(dict(zip(cols, fields)))
    return out


# ------------------------------------------------------- reglas de negocio

def _is_quote_only(cat_id, categorias_by_id) -> bool:
    while cat_id is not None:
        if cat_id == QUOTE_ONLY_CATEGORY_ID:
            return True
        cat_id = categorias_by_id.get(cat_id, {}).get("parent_id")
    return False


def _display_price_producto(p) -> float:
    old = p.get("old_price")
    if old is not None and float(old) > 0 and float(old) < float(p["price"]):
        return float(old)
    return float(p["price"])


def _display_price_variante(v, p) -> float:
    efectivo = float(v["price"]) if v.get("price") is not None else float(p["price"])
    if v.get("price") is not None:
        old = v.get("old_price")
    else:
        old = v.get("old_price") if v.get("old_price") is not None else p.get("old_price")
    if old is not None and float(old) > 0 and float(old) < efectivo:
        return float(old)
    return efectivo


def construir_catalogo_real() -> list[tuple[str, list[tuple[str, float, float]]]]:
    sql = SQL_DUMP.read_text(encoding="utf-8")
    categorias = {c["id"]: c for c in parse_insert(sql, "categories")}
    colores = {c["id"]: c["name"] for c in parse_insert(sql, "colors")}
    materiales = {m["id"]: m["name"] for m in parse_insert(sql, "materials")}
    productos = parse_insert(sql, "products")
    variantes = parse_insert(sql, "product_variants")

    variantes_por_producto: dict[int, list[dict]] = {}
    for v in variantes:
        variantes_por_producto.setdefault(v["product_id"], []).append(v)

    filas = []  # (categoria_nombre, nombre_item, precio)
    for p in productos:
        if not p["active"]:
            continue
        cat = categorias.get(p["category_id"])
        if cat is None or _is_quote_only(p["category_id"], categorias):
            continue

        modo = p["variant_mode"]
        candidatas = [v for v in variantes_por_producto.get(p["id"], []) if v["is_active"]]
        if modo == "color":
            activas = [v for v in candidatas if v["color_id"] is not None and v["material_id"] is None]
        elif modo == "material":
            activas = [v for v in candidatas if v["color_id"] is None and v["material_id"] is not None]
        elif modo == "both":
            activas = [v for v in candidatas if v["color_id"] is not None and v["material_id"] is not None]
        else:
            activas = [v for v in candidatas if v["color_id"] is None and v["material_id"] is None]

        if not activas:
            filas.append((cat["name"], p["name"], _display_price_producto(p)))
            continue

        for v in activas:
            partes = [x for x in (colores.get(v["color_id"]), materiales.get(v["material_id"]), v.get("medida")) if x]
            nombre = (p["name"] + " — " + " ".join(partes)).strip(" —") if partes else p["name"]
            filas.append((cat["name"], nombre, _display_price_variante(v, p)))

    por_categoria: dict[str, list[tuple[str, float]]] = {}
    for cat_nombre, nombre, precio in filas:
        por_categoria.setdefault(cat_nombre, []).append((nombre, precio))

    catalogo = []
    for cat_nombre, items in por_categoria.items():
        con_demanda = []
        for nombre, precio in items:
            # No hay historial real de ventas en este dump (es solo catalogo) -- se
            # estima una demanda base inversamente proporcional al precio, igual de
            # "a ojo" que los valores a mano de app/demo.py::CATALOGO.
            base = round(max(0.3, min(4.5, 320 / precio)), 2)
            con_demanda.append((nombre, precio, base))
        catalogo.append((cat_nombre, con_demanda))
    return catalogo


def main():
    catalogo = construir_catalogo_real()
    total = sum(len(items) for _, items in catalogo)
    print(f"Categorias: {len(catalogo)} -- productos/variantes sellables: {total}\n")
    for cat_nombre, items in catalogo:
        print(f"[{cat_nombre}] ({len(items)})")
        for nombre, precio, base in items:
            print(f"   {nombre:<45} S/ {precio:>8.2f}   base={base}")
        print()

    if "--aplicar" not in sys.argv:
        print("Dry-run: no se tocó la base de datos. Vuelve a correr con --aplicar para cargarlo de verdad.")
        return

    from datetime import datetime

    from sqlalchemy import delete, select
    from app import models as m
    from app import demo
    from app.cli import purgar_demo
    from app.db import SessionLocal

    # El plan de tesis pide histórico 2023-2025 (entrenar con 2023-2024, probar con 2025 --
    # ver TESIS/INFORME_INTEGRACION.md secciones 3.10/4). `fin` ancla la simulación ahí en vez
    # de en "hoy": de lo contrario el corte 80/20 de ml.py::_corte quedaría en 2024-2025/2026.
    #
    # ml.py descarta los primeros 28 días de cada producto (lag28 queda NaN), así que si la
    # simulación arranca justo en 2023-01-01 el rango "útil" que ve _corte() queda a 28 días de
    # cumplir 3 años exactos -- y su heurística (`span >= 3*365`) elige una ventana de prueba
    # más chica que el año completo. Por eso se arranca ~5 semanas antes, de puro colchón: esos
    # días de "2022" nunca entran como año de entrenamiento con nombre propio, solo rellenan el
    # lag, y así el corte cae en 2025-01-01 (prueba = 2025 completo, como pide el plan).
    BURN_IN_DIAS = 35
    fin = datetime(2026, 1, 1)
    dias = (fin - datetime(2023, 1, 1)).days + BURN_IN_DIAS  # 1096 + colchón

    db = SessionLocal()
    try:
        if db.scalar(select(m.Producto.id).limit(1)):
            purgar_demo(db)
        # purgar_demo deja la fila `ajuste` en valor="0" (no la borra); sembrar()
        # inserta una fila NUEVA con la misma clave, lo que viola la unicidad.
        db.execute(delete(m.Ajuste).where(m.Ajuste.clave == "datos_demo"))
        db.commit()
        demo.sembrar(db, dias=dias, catalogo=catalogo, fin=fin)
    finally:
        db.close()


if __name__ == "__main__":
    main()
