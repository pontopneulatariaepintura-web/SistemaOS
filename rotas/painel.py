"""Painel inicial com o resumo da oficina."""

from flask import Blueprint, render_template
from sqlalchemy import case, func

from extensions import db
from models import OS, EstoqueParaBrisa, EstoquePeca
from oficina.constantes import STATUS_FLOW
from oficina.cilia import fora_do_financeiro
from oficina.prazos import montar_alertas_prazo
from oficina.seguranca import login_required

bp = Blueprint("painel", __name__)


@bp.route("/")
@login_required
def dashboard():
    # Poucas consultas: o banco fica longe do servidor e cada ida custa caro.
    ordens = OS.query.all()
    por_status = {status: 0 for status in STATUS_FLOW}
    for o in ordens:
        if o.status in por_status:
            por_status[o.status] += 1
    em_andamento = sum(1 for o in ordens if o.status != "FINALIZADA")
    em_aberto = [o for o in ordens if o.fechamento_id is None and not fora_do_financeiro(o)]

    pecas = db.session.query(
        func.count(EstoquePeca.id),
        func.coalesce(func.sum(func.coalesce(EstoquePeca.quantidade, 0) * func.coalesce(EstoquePeca.valor_unitario, 0)), 0),
        func.count(case((EstoquePeca.quantidade <= EstoquePeca.estoque_minimo, 1))),
    ).one()
    brisas = db.session.query(
        func.count(EstoqueParaBrisa.id),
        func.count(case((EstoqueParaBrisa.quantidade <= EstoqueParaBrisa.estoque_minimo, 1))),
    ).one()

    return render_template(
        "painel.html",
        por_status=por_status,
        em_andamento=em_andamento,
        financeiro_aberto=sum(o.valor_total for o in em_aberto),
        os_em_aberto=len(em_aberto),
        total_itens_estoque=pecas[0],
        valor_estoque=pecas[1] or 0,
        estoque_baixo=pecas[2],
        total_para_brisas=brisas[0],
        para_brisas_baixo=brisas[1],
        prazo_alertas=montar_alertas_prazo(ordens),
    )
