"""Painel inicial com o resumo da oficina."""

from flask import Blueprint, render_template
from sqlalchemy import func

from extensions import db
from models import OS, EstoqueParaBrisa, EstoquePeca
from oficina.constantes import STATUS_FLOW
from oficina.financeiro import ordens_em_aberto
from oficina.prazos import montar_alertas_prazo
from oficina.seguranca import login_required

bp = Blueprint("painel", __name__)


@bp.route("/")
@login_required
def dashboard():
    # Uma consulta so para contar as OS de cada status.
    contagem = dict(db.session.query(OS.status, func.count(OS.id)).group_by(OS.status).all())
    por_status = {status: contagem.get(status, 0) for status in STATUS_FLOW}
    em_andamento = sum(qtd for status, qtd in contagem.items() if status != "FINALIZADA")

    financeiro_aberto = sum(o.valor_total for o in ordens_em_aberto())

    valor_estoque = db.session.query(
        func.coalesce(func.sum(func.coalesce(EstoquePeca.quantidade, 0) * func.coalesce(EstoquePeca.valor_unitario, 0)), 0)
    ).scalar()

    return render_template(
        "painel.html",
        por_status=por_status,
        em_andamento=em_andamento,
        financeiro_aberto=financeiro_aberto,
        os_em_aberto=OS.query.filter(OS.fechamento_id.is_(None)).count(),
        total_itens_estoque=EstoquePeca.query.count(),
        valor_estoque=valor_estoque or 0,
        estoque_baixo=EstoquePeca.query.filter(EstoquePeca.quantidade <= EstoquePeca.estoque_minimo).count(),
        total_para_brisas=EstoqueParaBrisa.query.count(),
        para_brisas_baixo=EstoqueParaBrisa.query.filter(
            EstoqueParaBrisa.quantidade <= EstoqueParaBrisa.estoque_minimo
        ).count(),
        prazo_alertas=montar_alertas_prazo(),
    )
