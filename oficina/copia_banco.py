"""Copia todos os dados de um banco antigo para o banco atual.

Usado para trocar o banco de regiao: no Render, DATABASE_URL aponta para o
banco novo e COPIAR_DE para o antigo. Na inicializacao, se o banco novo ainda
nao tem nenhuma OS, os dados sao copiados em segundo plano, numa transacao so
(se cair no meio, nada fica pela metade e a copia recomeca no proximo inicio).
O banco antigo so e lido, nunca alterado."""

import logging
import re
import threading

from sqlalchemy import create_engine, func, inspect, select, text

from config import normalizar_url
from extensions import db

log = logging.getLogger("copia_banco")
LOTE = 25

situacao = {"estado": "desligada", "detalhe": ""}


def _tabelas():
    return list(db.metadata.sorted_tables)  # ordem que respeita as chaves estrangeiras


def _ajustar_sequencias(conexao):
    if conexao.dialect.name != "postgresql":
        return
    for tabela in _tabelas():
        if "id" not in tabela.c:
            continue
        nome = tabela.name.replace('"', '""')
        conexao.execute(text(
            f"SELECT setval(pg_get_serial_sequence('\"{nome}\"', 'id'), "
            f"COALESCE((SELECT MAX(id) FROM \"{nome}\"), 1), "
            f"(SELECT MAX(id) FROM \"{nome}\") IS NOT NULL)"
        ))


def host(url):
    """So o servidor do banco (sem usuario e senha), para mostrar na tela."""
    achado = re.search(r"@([^/:?\s'\"]+)", url or "")
    return achado.group(1) if achado else ("sqlite" if "sqlite" in (url or "") else "?")


def copiar(url_origem, engine_destino):
    origem = None
    try:
        origem = create_engine(normalizar_url(url_origem), pool_pre_ping=True)
        with origem.connect() as leitura, engine_destino.begin() as escrita:
            tabela_os = db.metadata.tables["os"]
            if escrita.execute(select(func.count()).select_from(tabela_os)).scalar():
                situacao.update(estado="pulada", detalhe="O banco novo já tem OS; nada foi copiado.")
                return
            colunas_origem = {}
            inspetor = inspect(leitura)
            for tabela in _tabelas():
                colunas_origem[tabela.name] = {c["name"] for c in inspetor.get_columns(tabela.name)} \
                    if inspetor.has_table(tabela.name) else set()

            for tabela in reversed(_tabelas()):
                escrita.execute(tabela.delete())  # tira o admin criado na inicializacao

            totais = {}
            for tabela in _tabelas():
                colunas = [c for c in tabela.c if c.name in colunas_origem[tabela.name]]
                if not colunas:
                    continue
                consulta = select(*colunas)
                if "id" in tabela.c:
                    consulta = consulta.order_by(tabela.c.id)
                resultado = leitura.execution_options(stream_results=True, yield_per=LOTE).execute(consulta)
                total = 0
                for lote in resultado.partitions(LOTE):
                    escrita.execute(tabela.insert(), [dict(zip([c.name for c in colunas], linha)) for linha in lote])
                    total += len(lote)
                    situacao["detalhe"] = f"{tabela.name}: {total} registro(s)"
                totais[tabela.name] = total
            _ajustar_sequencias(escrita)
        situacao.update(estado="concluida", detalhe=", ".join(f"{k}: {v}" for k, v in totais.items()))
        log.warning("Copia do banco antigo concluida: %s", situacao["detalhe"])
    except Exception as erro:  # noqa: BLE001
        situacao.update(estado="erro", detalhe=str(erro)[:300])
        log.exception("Copia do banco antigo falhou")
    finally:
        if origem is not None:
            origem.dispose()


def iniciar_se_pedido(app):
    """A copia comeca no primeiro acesso (dentro do processo que atende o site,
    e nao no processo principal do gunicorn, que nao deve abrir conexoes)."""
    url = (app.config.get("COPIAR_DE") or "").strip()
    if not url:
        return
    situacao.update(estado="aguardando", detalhe="começa no primeiro acesso ao site",
                    origem=host(url), destino=host(app.config.get("SQLALCHEMY_DATABASE_URI")))
    trava = threading.Lock()
    iniciada = []

    @app.before_request
    def comecar_copia():
        if iniciada:
            return
        with trava:
            if iniciada:
                return
            iniciada.append(True)
            situacao.update(estado="copiando", detalhe="começando")

            def rodar():
                with app.app_context():
                    copiar(url, db.engine)

            threading.Thread(target=rodar, name="copia-banco", daemon=True).start()
