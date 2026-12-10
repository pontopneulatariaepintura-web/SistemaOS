"""Preparacao do banco na inicializacao: cria tabelas, adiciona colunas novas
em bancos antigos e garante que exista o usuario admin."""

from flask import current_app
from sqlalchemy import inspect, text
from werkzeug.security import generate_password_hash

from extensions import db
from models import User

# Colunas que foram adicionadas depois da primeira versao do sistema.
# Bancos criados antes delas recebem um ALTER TABLE automatico.
COLUNAS_ADICIONADAS = {
    "os": {
        "tipo_reparo": "VARCHAR(60)",
        "carro_modelo": "VARCHAR(120)",
        "custo_pecas": "FLOAT",
        "orcamento": "FLOAT",
        "franquia": "FLOAT",
        "veiculo_terceiro": "BOOLEAN",
        "total_receber": "FLOAT",
        "valor_negociado": "FLOAT",
        "contrapartida_financeira": "FLOAT",
        "faturado_maxpar": "FLOAT",
        "valor_os": "FLOAT",
        "tipo_operacao": "VARCHAR(30)",
        "descricao_servico": "TEXT",
        "data_criacao": "{timestamp}",
        "ultima_atualizacao": "{timestamp}",
        "fechamento_id": "INTEGER",
        "checklist_id": "INTEGER",
        "origem_id": "VARCHAR(40)",
        "numero_anterior": "VARCHAR(60)",
    },
    "os_foto": {
        "miniatura": "{blob}",
        "tipo": "VARCHAR(20)",
        "origem_url": "VARCHAR(255)",
    },
    "estoque_peca_foto": {
        "origem_url": "VARCHAR(255)",
        "miniatura": "{blob}",
    },
    "checklist_foto": {
        "miniatura": "{blob}",
    },
    "fechamento_financeiro": {
        "total_valor_negociado": "FLOAT",
        "total_contrapartida_financeira": "FLOAT",
        "total_faturado_maxpar": "FLOAT",
    },
    "fechamento_financeiro_item": {
        "veiculo": "VARCHAR(120)",
        "valor_negociado": "FLOAT",
        "contrapartida_financeira": "FLOAT",
        "faturado_maxpar": "FLOAT",
        "valor_os": "FLOAT",
    },
    "estoque_peca": {
        "condicao": "VARCHAR(30)",
        "originalidade": "VARCHAR(30)",
        "vendido": "BOOLEAN",
        "vendido_em": "{timestamp}",
        "origem_id": "VARCHAR(40)",
    },
}


def garantir_colunas():
    inspector = inspect(db.engine)
    timestamp = "TIMESTAMP" if db.engine.dialect.name == "postgresql" else "DATETIME"
    blob = "BYTEA" if db.engine.dialect.name == "postgresql" else "BLOB"

    for tabela, colunas in COLUNAS_ADICIONADAS.items():
        existentes = {coluna["name"] for coluna in inspector.get_columns(tabela)}
        for nome, tipo in colunas.items():
            if nome not in existentes:
                tipo_sql = tipo.format(timestamp=timestamp, blob=blob)
                db.session.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {nome} {tipo_sql}"))
    db.session.commit()


def garantir_admin():
    if User.query.filter_by(username="admin").first():
        return
    db.session.add(
        User(
            username="admin",
            password=generate_password_hash(current_app.config["ADMIN_PASSWORD"]),
            role="admin",
        )
    )
    db.session.commit()


def preparar_banco():
    db.create_all()
    garantir_colunas()
    garantir_admin()
    from oficina.numeracao import numerar_antigas
    numerar_antigas()
    marcar_historico_cilia()


def marcar_historico_cilia():
    """Orcamentos antigos do Cilia (importados ja fechados) viram so historico."""
    from models import OS
    from oficina.cilia import HISTORICO
    alteradas = OS.query.filter(OS.origem_id.like("cilia-%"), OS.status == "FINALIZADA",
                                OS.criado_por == "cilia").update({"criado_por": HISTORICO}, synchronize_session=False)
    if alteradas:
        db.session.commit()
