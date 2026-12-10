"""Paginas do sistema, separadas por assunto (cada arquivo e um Blueprint)."""

from rotas import auth, checklists, estoque, financeiro, importacao, ordens, painel, para_brisas, usuarios


def registrar_rotas(app):
    for modulo in (auth, painel, ordens, checklists, financeiro, estoque, para_brisas, usuarios, importacao):
        app.register_blueprint(modulo.bp)
