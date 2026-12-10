"""Configuracoes do sistema, lidas das variaveis de ambiente."""

import os
from datetime import timedelta

CHAVE_PADRAO = "troque-esta-chave-em-producao"


def _url_banco():
    url = os.getenv("DATABASE_URL", "sqlite:///database.db")
    # O Render entrega "postgres://", mas o SQLAlchemy exige "postgresql://".
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", CHAVE_PADRAO)
    SQLALCHEMY_DATABASE_URI = _url_banco()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Reconecta sozinho se o Postgres do Render derrubar a conexao ociosa.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    PERMANENT_SESSION_LIFETIME = timedelta(hours=8)
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # limite de upload por envio (fotos)

    # Fotos e arquivos estaticos podem ficar em cache no navegador por 1 dia.
    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24

    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "1234")
