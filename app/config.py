from typing import Literal

from pydantic import BaseModel, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DbSettings(BaseModel):
    url: str = Field(
        default="sqlite+aiosqlite:///:memory:", description="SqlLite connection URL"
    )


class Settings(BaseSettings):
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="DEBUG")

    ADMIN_USER: str = "admin"
    ADMIN_PASSWORD: SecretStr = SecretStr("admin")
    # Настройки сервера
    HOST: str = "0.0.0.0"
    PORT: int = 8000

    db: DbSettings = Field(default_factory=DbSettings)

    # Настройка для чтения из .env файла
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


# Создаем экземпляр настроек для использования в проекте
settings = Settings()
