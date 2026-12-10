"""Financeiro das OS em aberto e relatorios de fechamento."""

from flask import Blueprint, flash, redirect, render_template, request, send_file, session, url_for

from extensions import db
from models import FechamentoFinanceiro
from oficina import financeiro as fin
from oficina.relatorios import MIME_DOCX, MIME_XLSX, gerar_docx_fechamento, gerar_xlsx_fechamento
from oficina.seguranca import admin_required, login_required

bp = Blueprint("financeiro", __name__)


@bp.route("/financeiro")
@login_required
def index():
    busca = (request.args.get("q") or "").strip()
    ordens = fin.ordens_em_aberto(busca)
    return render_template(
        "financeiro/index.html",
        ordens=ordens,
        totais=fin.calcular_totais(ordens),
        fechamentos=FechamentoFinanceiro.query.order_by(FechamentoFinanceiro.id.desc()).all(),
        busca=busca,
    )


@bp.route("/financeiro/excel_aberto")
@login_required
def excel_aberto():
    busca = (request.args.get("q") or "").strip()
    ordens = fin.ordens_em_aberto(busca, mais_recentes_primeiro=False)
    if not ordens:
        flash("Não há OS em aberto para gerar o Excel.", "warning")
        return redirect(url_for("financeiro.index"))

    fechamento, itens = fin.previa_fechamento(ordens, session.get("username"))
    return send_file(gerar_xlsx_fechamento(fechamento, itens), mimetype=MIME_XLSX,
                     as_attachment=True, download_name="financeiro-aberto.xlsx")


@bp.route("/financeiro/fechar", methods=["POST"])
@admin_required
def fechar():
    ordens = fin.ordens_em_aberto(mais_recentes_primeiro=False)
    if not ordens:
        flash("Não há valores em aberto para fechar.", "warning")
        return redirect(url_for("financeiro.index"))

    fechamento, itens = fin.fechar(ordens, session.get("username"))
    return send_file(gerar_xlsx_fechamento(fechamento, itens), mimetype=MIME_XLSX,
                     as_attachment=True, download_name=f"fechamento-financeiro-{fechamento.id}.xlsx")


@bp.route("/financeiro/relatorio/<int:id>")
@login_required
def relatorio(id):
    fechamento = db.get_or_404(FechamentoFinanceiro, id)
    return render_template("impressao/fechamento.html", fechamento=fechamento,
                           itens=fin.itens_do_fechamento(fechamento.id))


@bp.route("/financeiro/relatorio/<int:id>/docx")
@login_required
def relatorio_docx(id):
    fechamento = db.get_or_404(FechamentoFinanceiro, id)
    arquivo = gerar_docx_fechamento(fechamento, fin.itens_do_fechamento(fechamento.id))
    return send_file(arquivo, mimetype=MIME_DOCX, as_attachment=True,
                     download_name=f"fechamento-financeiro-{fechamento.id}.docx")


@bp.route("/financeiro/relatorio/<int:id>/xlsx")
@login_required
def relatorio_xlsx(id):
    fechamento = db.get_or_404(FechamentoFinanceiro, id)
    arquivo = gerar_xlsx_fechamento(fechamento, fin.itens_do_fechamento(fechamento.id))
    return send_file(arquivo, mimetype=MIME_XLSX, as_attachment=True,
                     download_name=f"fechamento-financeiro-{fechamento.id}.xlsx")
