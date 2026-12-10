"""Paginas do sistema, separadas por assunto (cada arquivo e um Blueprint)."""

from rotas import auth, estoque, financeiro, ordens, painel, para_brisas, usuarios


def registrar_rotas(app):
    for modulo in (auth, painel, ordens, financeiro, estoque, para_brisas, usuarios):
        app.register_blueprint(modulo.bp)
