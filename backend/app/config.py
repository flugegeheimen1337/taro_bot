from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_BACKEND = Path(__file__).resolve().parents[1]
_REPO = _BACKEND.parent
ROOT = _REPO if (_REPO / "certs" / "russian_trusted_root_ca.pem").exists() else _BACKEND
WEAK_PASSWORDS = {"", "admin", "changeme", "password", "admin123", "12345678"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    dev_mode: bool = True
    database_url: str = "postgresql+psycopg://taro:taro@127.0.0.1:5432/taro"
    session_secret: str = "dev-only-secret-change-me-please-32b"
    session_ttl_days: int = 30
    admin_email: str = "admin@example.com"
    admin_password: str = "admin"
    media_root: str = str(ROOT / "media")
    public_base_url: str = "http://127.0.0.1:5173"
    cors_origins: str = "http://127.0.0.1:5173,http://localhost:5173"
    max_bot_token: str = ""
    max_bot_username: str = ""
    max_webhook_secret: str = ""
    max_webhook_url: str = ""
    max_auto_subscribe: bool = False
    auth_data_ttl_seconds: int = 3600
    payment_provider: str = "mock"
    yookassa_shop_id: str = ""
    yookassa_secret_key: str = ""
    russian_ca_path: str = str(ROOT / "certs" / "russian_trusted_root_ca.pem")
    seed_on_start: bool = True
    generate_card_images: bool = True
    rate_limit_enabled: bool = True
    dev_max_user_id: int = 9000000000001
    free_readings_default: int = 2

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def assert_runtime_safe(settings: Settings | None = None) -> None:
    """Production отказывается стартовать с тестовой авторизацией и mock-оплатой."""
    settings = settings or get_settings()
    if not settings.is_production:
        return
    problems: list[str] = []
    if settings.dev_mode:
        problems.append("DEV_MODE=true недопустим в production")
    if settings.payment_provider.strip().lower() == "mock":
        problems.append("PAYMENT_PROVIDER=mock недопустим в production")
    if settings.admin_password.strip().lower() in WEAK_PASSWORDS:
        problems.append("ADMIN_PASSWORD слишком простой для production")
    secret = settings.session_secret.strip()
    if len(secret) < 32 or "change-me" in secret or "replace-with" in secret or secret.startswith("dev-only"):
        problems.append("SESSION_SECRET должен быть случайной строкой не короче 32 символов")
    if settings.max_bot_token and not settings.max_webhook_secret:
        problems.append("MAX_WEBHOOK_SECRET обязателен, если задан токен бота")
    if settings.payment_provider.strip().lower() == "yookassa" and (
        not settings.yookassa_shop_id or not settings.yookassa_secret_key
    ):
        problems.append("Для ЮKassa нужны YOOKASSA_SHOP_ID и YOOKASSA_SECRET_KEY")
    if problems:
        raise RuntimeError("Запуск остановлен: " + "; ".join(problems))
