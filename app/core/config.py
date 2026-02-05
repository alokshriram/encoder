from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_prefix": "", "case_sensitive": False}

    database_url: str = "postgresql+asyncpg://encoder:encoder_dev@localhost:5432/encoder"
    database_echo: bool = False

    redis_url: str = "redis://localhost:6379/0"
    cache_enabled: bool = True

    app_name: str = "Medical Code Encoder"
    app_version: str = "0.1.0"
    debug: bool = False


settings = Settings()
