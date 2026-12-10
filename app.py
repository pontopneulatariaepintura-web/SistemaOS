"""Sistema de OS - Ponto do Pneu Lataria e Pintura.

Rodar local:   python app.py      (abre em http://127.0.0.1:5000)
Producao:      gunicorn app:app
"""

import logging
import os

from flask import Flask, render_template, session

from config import CHAVE_PADRAO, Config
from extensions import db
from oficina import util
from oficina.banco import preparar_banco
from oficina.constantes import NOME_OFICINA, STATUS_FLOW, STATUS_LABELS
from oficina.seguranca import registrar_seguranca
from rotas import registrar_rotas

# Pasta do projeto (funciona tambem quando o arquivo e executado via exec()).
BASE_DIR = os.path.dirname(os.path.abspath(globals().get("__file__", "app.py")))


def create_app(config_class=Config):
    app = Flask(
        __name__,
        root_path=BASE_DIR,
        instance_path=os.path.join(BASE_DIR, "instance"),
    )
    app.config.from_object(config_class)

    if app.config["SECRET_KEY"] == CHAVE_PADRAO and os.getenv("DATABASE_URL"):
        logging.warning("SECRET_KEY padrao em uso. Defina SECRET_KEY nas variaveis de ambiente.")

    db.init_app(app)
    registrar_seguranca(app)
    registrar_rotas(app)
    _registrar_filtros(app)
    _registrar_erros(app)

    @app.route("/favicon.ico")
    def favicon():
        return app.send_static_file("img/favicon.png")

    @app.context_processor
    def dados_globais():
        return {
            "usuario_logado": session.get("username"),
            "perfil_logado": session.get("role"),
            "nome_oficina": NOME_OFICINA,
            "status_flow": STATUS_FLOW,
            "status_labels": STATUS_LABELS,
        }

    versoes = {}

    @app.url_defaults
    def versao_estatico(endpoint, valores):
        """Poe ?v=<data do arquivo> nos arquivos estaticos: o navegador guarda por
        um ano e so baixa de novo quando o arquivo muda."""
        if endpoint != "static" or "filename" not in valores or "v" in valores:
            return
        nome = valores["filename"]
        if nome not in versoes:
            try:
                versoes[nome] = int(os.path.getmtime(os.path.join(app.static_folder, nome)))
            except OSError:
                versoes[nome] = 0
        valores["v"] = versoes[nome]

    @app.route("/saude")
    def saude():  # para monitor externo manter o servidor acordado (nao usa o banco)
        return "ok", 200, {"Cache-Control": "no-store"}

    with app.app_context():
        preparar_banco()
        # Fecha as conexoes abertas na preparacao: se o gunicorn criar os
        # processos depois daqui, cada um abre as suas (conexao SSL nao pode ser dividida).
        db.engine.dispose()
    from oficina.copia_banco import iniciar_se_pedido
    iniciar_se_pedido(app)

    return app


def _registrar_filtros(app):
    app.add_template_filter(util.format_brl, "brl")
    app.add_template_filter(util.format_data, "data")
    app.add_template_filter(util.format_data_hora, "data_hora")
    app.add_template_filter(util.format_numero, "numero")
    app.add_template_filter(util.somar, "somar")


def _registrar_erros(app):
    @app.errorhandler(404)
    def nao_encontrado(_erro):
        return render_template("erro.html", titulo="Página não encontrada",
                               mensagem="O endereço não existe ou o registro foi excluído."), 404

    @app.errorhandler(413)
    def arquivo_grande(_erro):
        return render_template("erro.html", titulo="Arquivo grande demais",
                               mensagem="Envie no máximo 16 MB por vez. Reduza o tamanho ou a quantidade de fotos."), 413

    @app.errorhandler(500)
    def erro_interno(_erro):
        db.session.rollback()
        return render_template("erro.html", titulo="Algo deu errado",
                               mensagem="O sistema não conseguiu concluir a ação. Tente de novo; se continuar, avise o administrador."), 500


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", 5000)), debug=False)
