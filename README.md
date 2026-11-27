# Sistema de gestión logística (Proteplus · Sedia y tienda física)

Aplicación web que centraliza el inventario, las ventas y las compras, calcula el punto de reorden de cada
producto, emite alertas de reposición y pronostica la demanda con LightGBM.

- **Backend:** Python, FastAPI, SQLAlchemy, PostgreSQL, LightGBM. Autenticación JWT con tres roles.
- **Frontend:** React, TypeScript, Vite. Se compila a archivos estáticos que sirve Nginx.
- **Sin Docker:** el despliegue usa servicios del sistema (systemd, Nginx, Gunicorn, PostgreSQL instalado).

```
logistica/
  backend/    API, reglas de inventario, ML, CLI y pruebas
  frontend/   Aplicación React
  deploy/     systemd, Nginx y Gunicorn
  plantilla_ventas.csv
```

## 1. Desarrollo en tu PC

Requisitos: Python 3.11+, Node 20+ y PostgreSQL 14+.

```bash
# Base de datos
sudo -u postgres psql -c "CREATE USER logistica WITH PASSWORD 'cambia_esta_clave'"
sudo -u postgres psql -c "CREATE DATABASE logistica OWNER logistica"

# Backend
cd backend
python -m venv ../.venv && source ../.venv/bin/activate      # en Windows: ..\.venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env                                         # edita DATABASE_URL, SECRET_KEY y SEDIA_API_KEY
python -m app.cli init                                       # crea tablas y los canales Sedia y Tienda física
python -m app.cli crear-admin --nombre "Tu nombre" --email tu@correo.pe
python -m uvicorn app.main:app --reload --port 8000

# Frontend (otra terminal)
cd frontend && npm install && npm run dev                    # http://localhost:5173
```

La documentación interactiva de la API queda en `http://localhost:8000/docs`.

## 2. Datos de prueba y datos reales

Para probar que todo funciona sin tocar datos reales:

```bash
python -m app.cli seed-demo        # 2 años de ventas simuladas, compras, conteos y usuarios *@demo.local (clave demo12345)
python -m app.cli batch            # entrena, evalúa y genera pronósticos
```

Con datos de demostración la interfaz muestra un aviso amarillo permanente. **Esos datos sirven para verificar el
sistema, no para los resultados de la tesis.** Antes de cargar los reales:

```bash
python -m app.cli purgar-demo      # borra productos, ventas, compras, conteos y usuarios demo
```

Carga del historial real: crea los productos en el sistema (pantalla Productos, o con la integración de Sedia) y
luego importa las ventas con un CSV (ver `plantilla_ventas.csv`):

```bash
python -m app.cli importar-ventas ventas_historicas.csv
```

El historial importado alimenta la demanda y el modelo, pero **no modifica el stock actual**: el stock se fija con
compras, movimientos y conteos físicos.

## 3. Integración con Sedia

Sedia envía datos al hub por HTTP con la cabecera `X-API-Key` (valor de `SEDIA_API_KEY` en `.env`).

| Método y ruta | Uso |
|---|---|
| `POST /api/ingest/sedia/productos` | Crea o actualiza productos (lista JSON). No toca el stock. |
| `POST /api/ingest/sedia/pedidos` | Registra un pedido pagado. Idempotente por `referencia`. |
| `POST /api/ingest/sedia/no-atendidos` | Intentos de compra bloqueados por producto agotado (alimentan el PQS). |
| `GET  /api/ingest/sedia/stock` | Stock actual por producto, para mostrar disponibilidad en la tienda. |

Ejemplo de pedido:

```json
{ "referencia": "SED-10045", "fecha": "2026-11-20T15:30:00",
  "cliente": { "nombre": "Ana Quispe", "documento": "45678912", "email": "ana@correo.pe" },
  "items": [ { "codigo_externo": "sedia-101", "cantidad": 2, "precio_unitario": 780 } ] }
```

Desde Laravel (ejemplo, al confirmarse el pago de un pedido):

```php
Http::withHeaders(['X-API-Key' => config('services.hub.key')])
    ->timeout(10)->retry(3, 500)
    ->post(config('services.hub.url') . '/api/ingest/sedia/pedidos', [
        'referencia' => (string) $order->id,
        'fecha' => $order->paid_at->toIso8601String(),
        'cliente' => ['nombre' => $order->customer_name, 'documento' => $order->document, 'email' => $order->email],
        'items' => $order->items->map(fn ($i) => [
            'codigo_externo' => (string) $i->product_id, 'cantidad' => $i->quantity, 'precio_unitario' => $i->price,
        ])->all(),
    ]);
```

Como el cliente ya pagó, un pedido de Sedia siempre se registra completo; si el stock del hub era menor, queda
negativo y se corrige con un conteo físico. Para medir el PQS en la web, Sedia debe avisar cuando bloquea una compra
por falta de stock (`/no-atendidos`): sin ese aviso, esa demanda perdida no queda registrada.

## 4. Reglas de negocio

- **Punto de reorden** = demanda diaria × lead time + stock de seguridad. **Stock de seguridad** = Z × σ × √lead time
  (Z = `NIVEL_Z`, por defecto 1.65). La demanda sale del modelo cuando hay pronóstico vigente y, si no, del promedio de los
  últimos 90 días. El lead time es el promedio real de las últimas recepciones del proveedor.
- **Alertas:** se abre una alerta cuando el stock llega al punto de reorden y se cierra al reponer.
- **Cantidad sugerida** = demanda prevista del horizonte + stock de seguridad − stock − unidades en tránsito.
- **Indicadores:** TEI = Σ min(sistema, físico) / Σ físico × 100 sobre los conteos del periodo; rotación = costo de ventas /
  valor promedio del inventario; PQS = pedidos no atendidos / (atendidos + no atendidos) × 100; TPR = días promedio
  entre emisión y recepción de las órdenes de compra.
- **Modelo:** un LightGBM global por día y producto (rezagos, medias móviles, calendario, precio, categoría). Partición
  temporal: entrena antes del corte y prueba después (los últimos 365 días si hay más de tres años de historia; si no,
  el último 20 %). Se compara con el pronóstico ingenuo (misma semana anterior) y el promedio móvil de 28 días, con MAE,
  RMSE y MAPE. Las métricas se miden con un paso adelante usando los valores reales de los rezagos.

## 5. Despliegue en un VPS Ubuntu (sin Docker)

```bash
sudo apt update && sudo apt install -y python3-venv postgresql nginx certbot python3-certbot-nginx nodejs npm
sudo adduser --system --group --home /opt/logistica logistica
# copia el proyecto a /opt/logistica (git clone, scp, etc.) y crea la base como en la sección 1

cd /opt/logistica && python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
cd backend && cp .env.example .env && nano .env             # claves reales, CORS_ORIGINS=https://tu-dominio.pe
sudo chown -R logistica:logistica /opt/logistica && sudo chmod 600 backend/.env
sudo -u logistica /opt/logistica/.venv/bin/python -m app.cli init
sudo -u logistica /opt/logistica/.venv/bin/python -m app.cli crear-admin --nombre "Tu nombre" --email tu@correo.pe

cd ../frontend && npm ci && npm run build                    # genera frontend/dist

sudo cp ../deploy/logistica-*.service ../deploy/logistica-batch.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now logistica-api logistica-batch.timer

sudo cp ../deploy/nginx.conf /etc/nginx/sites-available/logistica   # edita el dominio
sudo ln -s /etc/nginx/sites-available/logistica /etc/nginx/sites-enabled/ && sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d tu-dominio.pe                                # HTTPS con Let's Encrypt
```

Revisar el proceso nocturno: `systemctl list-timers | grep logistica` y `journalctl -u logistica-batch`.
Respaldo de la base: `pg_dump -U logistica logistica > respaldo.sql` (conviene programarlo con cron).

## 6. Pruebas

```bash
cd backend && pytest -q          # 11 pruebas: roles, ventas, PQS, integración, compras/TPR, reorden, TEI, modelo
```

Para correrlas contra PostgreSQL: `TEST_DATABASE_URL=postgresql+psycopg://... pytest -q` (la base de pruebas se vacía).

<!-- redeploy trigger: forzar nuevo build limpio tras cache corrupto de BuildKit -->
