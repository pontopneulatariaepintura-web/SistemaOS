"""Para-brisas em estoque."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from extensions import db
from models import EstoqueParaBrisa
from oficina.constantes import LADOS_PARA_BRISA
from oficina.seguranca import admin_required, login_required
from oficina.util import to_float, to_int, to_int_or_none

bp = Blueprint("para_brisas", __name__)


def _preencher(item, form):
    item.veiculo = form.get("veiculo", "").strip()
    item.modelo = form.get("modelo", "").strip()
    item.ano_inicial = to_int_or_none(form.get("ano_inicial"))
    item.ano_final = to_int_or_none(form.get("ano_final"))
    item.lado = (form.get("lado") or "Dianteiro").strip()
    item.codigo = form.get("codigo", "").strip()
    item.fornecedor = form.get("fornecedor", "").strip()
    item.quantidade = max(to_int(form.get("quantidade")), 0)
    item.estoque_minimo = max(to_int(form.get("estoque_minimo")), 0)
    item.valor_unitario = max(to_float(form.get("valor_unitario")), 0)
    item.localizacao = form.get("localizacao", "").strip()


def _tela_formulario(item):
    return render_template("para_brisas/formulario.html", item=item, lados=LADOS_PARA_BRISA)


@bp.route("/para_brisas")
@login_required
def index():
    itens = EstoqueParaBrisa.query.order_by(EstoqueParaBrisa.veiculo, EstoqueParaBrisa.modelo).all()
    return render_template(
        "para_brisas/index.html",
        itens=itens,
        total_unidades=sum(i.quantidade or 0 for i in itens),
        valor_total=sum(i.valor_total for i in itens),
    )


@bp.route("/para_brisas/novo", methods=["GET", "POST"])
@login_required
def novo():
    if request.method == "POST":
        item = EstoqueParaBrisa()
        _preencher(item, request.form)
        if not item.veiculo:
            flash("Informe o veículo do para-brisa.", "danger")
            return _tela_formulario(item)
        db.session.add(item)
        db.session.commit()
        flash("Para-brisa adicionado ao estoque.", "success")
        return redirect(url_for("para_brisas.index"))

    return _tela_formulario(None)


@bp.route("/para_brisas/editar/<int:id>", methods=["GET", "POST"])
@login_required
def editar(id):
    item = db.get_or_404(EstoqueParaBrisa, id)

    if request.method == "POST":
        if not request.form.get("veiculo", "").strip():
            flash("Informe o veículo do para-brisa.", "danger")
            return _tela_formulario(item)
        _preencher(item, request.form)
        db.session.commit()
        flash("Para-brisa atualizado.", "success")
        return redirect(url_for("para_brisas.index"))

    return _tela_formulario(item)


@bp.route("/para_brisas/excluir/<int:id>", methods=["POST"])
@admin_required
def excluir(id):
    item = db.get_or_404(EstoqueParaBrisa, id)
    db.session.delete(item)
    db.session.commit()
    flash("Para-brisa removido do estoque.", "success")
    return redirect(url_for("para_brisas.index"))
