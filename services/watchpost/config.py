from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Read from the environment, such as WATCHPOST_KAFKA. The defaults fit `docker compose up` on this computer."""

    model_config = SettingsConfigDict(env_prefix="WATCHPOST_")

    database_url: str = "postgresql://watchpost_app:practice-only@localhost:5744/watchpost"
    owner_url: str = "postgresql://postgres:practice-only@localhost:5744/watchpost"  # only setup uses it
    mongo_url: str = "mongodb://localhost:27744"
    mongo_database: str = "watchpost"
    kafka: str = "127.0.0.1:9744"
    prefix: str = ""  # goes before topic and group names, so tests don't touch the real ones
    ingest_url: str = "http://localhost:8701"
    secure_cookies: bool = False  # set to true wherever the site uses https
    practice_key: str = ""  # when set, there are practice accounts and buttons that start practice attacks
    ai_enabled: bool = False
    health_port: int = 9000


settings = Settings()
