from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import settings
from .routers import analitica, auth, catalogo, integracion, operaciones

app = FastAPI(title="Sistema de gestión logística", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=False,
                   allow_methods=["*"], allow_headers=["*"])

api = APIRouter(prefix="/api")
for r in (auth.router, catalogo.router, operaciones.router, analitica.router, integracion.router):
    api.include_router(r)
app.include_router(api)


@app.get("/salud")
def salud():
    return {"ok": True}
