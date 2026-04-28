import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[4]  # project root


class Settings:
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://tax360:tax360pass@localhost:5432/tax360"
    )
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "480"))

    ARTIFACT_DIR: Path = Path(os.getenv("TAX360_ARTIFACT_DIR", str(ROOT_DIR / "artifacts")))
    DATA_DIR: Path = Path(os.getenv("TAX360_BASE_DIR", str(ROOT_DIR / "data" / "sample")))
    MODEL_VERSION: str = os.getenv("MODEL_VERSION", "1.0")

    ADMIN_TOKEN: str = os.getenv("TAX360_ADMIN_TOKEN", "")

    CORS_ORIGINS: list = ["*"]


settings = Settings()
