"""Leitura de configuração sem dependência do Streamlit nos serviços."""

import os
from pathlib import Path

from dotenv import dotenv_values
from psycopg.conninfo import conninfo_to_dict


ROOT = Path(__file__).resolve().parents[3]
GOOGLE_METADATA = "https://accounts.google.com/.well-known/openid-configuration"


def database_url(secrets):
    url = (secrets.get("database", {}).get("url") or os.getenv("SIT_DATABASE_URL")
           or dotenv_values(ROOT / ".env").get("SIT_DATABASE_URL"))
    if not url:
        raise ValueError("Configure a conexão restrita do banco da aplicação.")
    config = conninfo_to_dict(url)
    if config.get("host") not in {"127.0.0.1", "localhost", "::1"}:
        if config.get("sslmode") not in {"require", "verify-ca", "verify-full"}:
            raise ValueError("Conexões remotas precisam exigir TLS.")
    return url


def google_configured(secrets):
    auth = secrets.get("auth", {})
    return (
        auth.get("server_metadata_url") == GOOGLE_METADATA
        and all(isinstance(auth.get(key), str) and auth[key]
                and "SUBSTITUA" not in auth[key]
                for key in ("client_id", "client_secret", "cookie_secret", "redirect_uri"))
    )
