from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Gemini (https://aistudio.google.com/apikey - free tier)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # SMTP (Gmail: smtp.gmail.com, port 587, app password)
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_sender_name: str = ""

    # OpenAlex
    openalex_base_url: str = "https://api.openalex.org"
    openalex_mailto: str = ""  # polite-pool contact email, no key required

    # Postgres (e.g. postgresql://user:password@localhost:5432/uni_finder)
    database_url: str = "postgresql+psycopg://uni_finder:uni_finder@localhost:5432/uni_finder"


settings = Settings()
