"""Configuracoes do sistema, lidas das variaveis de ambiente."""

import os
import re
from datetime import timedelta

CHAVE_PADRAO = "troque-esta-chave-em-producao"


def _url_banco():
    return normalizar_url(os.getenv("DATABASE_URL") or "sqlite:///database.db")


def normalizar_url(url):
    url = (url or "").strip()
    # Se foi colado um trecho de codigo (ex.: snippet do Neon), pega so o endereco.
    achado = re.search(r"postgres(?:ql)?(?:\+\w+)?://[^\s'\"`]+", url)
    if achado:
        url = achado.group(0)
    # O sistema usa o driver psycopg2 (pacote psycopg2-binary). O driver vai
    # explicito porque o SQLAlchemy 2.1 mudou o padrao de "postgresql://".
    for prefixo in ("postgres://", "postgresql://", "postgresql+psycopg://", "postgresql+psycopg2://"):
        if url.startswith(prefixo):
            url = "postgresql+psycopg2://" + url[len(prefixo):]
            break
    return url


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", CHAVE_PADRAO)
    SQLALCHEMY_DATABASE_URI = _url_banco()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # Endereco do banco antigo, so durante uma troca de banco (ver oficina/copia_banco.py)
    COPIAR_DE = os.getenv("COPIAR_DE", "")
    # Reconecta sozinho se o Postgres do Render derrubar a conexao ociosa.
    SQLALCHEMY_ENGINE_OPTIONS = {
        # Sem "pre_ping" (que gastava uma ida ao banco a cada pagina); a conexao
        # e renovada antes do Neon derrubar as paradas (5 min).
        "pool_pre_ping": False,
        "pool_recycle": 240,
    }

    PERMANENT_SESSION_LIFETIME = timedelta(days=30)  # com "manter conectado"; sem ele a sessao cai apos 8h parada
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    MAX_CONTENT_LENGTH = 16 * 1024 * 1024  # limite de upload por envio (fotos)

    # Fotos e arquivos estaticos podem ficar em cache no navegador por 1 dia.
    SEND_FILE_MAX_AGE_DEFAULT = 60 * 60 * 24 * 365  # urls levam ?v=, entao pode guardar muito tempo

    ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "1234")
