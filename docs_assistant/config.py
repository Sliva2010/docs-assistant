from __future__ import annotations

from typing import Annotated

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки из окружения или .env (см. .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    company_name: str = "Барбершоп «Бритва»"
    data_dir: str = "data"
    admin_token: SecretStr = SecretStr("")
    allowed_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["*"])

    # GigaChat. Без ключа ассистент работает в режиме цитат: показывает найденные фрагменты без генерации.
    gigachat_credentials: SecretStr | None = None
    gigachat_scope: str = "GIGACHAT_API_PERS"
    gigachat_model: str = "GigaChat-2"
    gigachat_base_url: str = "https://api.giga.chat/v1"
    gigachat_auth_url: str = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"

    # Куда слать заявки, если ассистент не нашёл ответ (необязательно)
    telegram_bot_token: SecretStr | None = None
    telegram_chat_id: str | None = None

    ask_rate_per_minute: int = 20
    # Доля смысловых слов вопроса, которая должна найтись во фрагменте, чтобы отвечать по нему
    min_coverage: float = 0.3

    @field_validator("allowed_origins", mode="before")
    @classmethod
    def _split(cls, value: object) -> object:
        return [v.strip() for v in value.split(",") if v.strip()] if isinstance(value, str) else value
