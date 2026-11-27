import os
from pathlib import Path


def _load_dotenv():
    p = Path(__file__).resolve().parent.parent / ".env"
    if p.exists():
        for line in p.read_text(encoding="utf8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()


class Settings:
    DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./dev.db")
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-cambiar")
    SEDIA_API_KEY = os.environ.get("SEDIA_API_KEY", "dev-sedia-key")
    TOKEN_MINUTES = int(os.environ.get("TOKEN_MINUTES", "480"))
    NIVEL_Z = float(os.environ.get("NIVEL_Z", "1.65"))
    HORIZONTE_DIAS = int(os.environ.get("HORIZONTE_DIAS", "30"))
    CORS_ORIGINS = [o.strip() for o in os.environ.get("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
    MODEL_DIR = Path(os.environ.get("MODEL_DIR", "./models"))


settings = Settings()
