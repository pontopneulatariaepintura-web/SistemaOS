"""Calculos do financeiro das OS e montagem dos fechamentos."""

from datetime import datetime

from extensions import db
from models import FechamentoFinanceiro, FechamentoFinanceiroItem, OS


def ordens_em_aberto(busca="", mais_recentes_primeiro=True):
    """OS que ainda nao entraram em nenhum fechamento."""
    query = OS.query.filter(OS.fechamento_id.is_(None))
    if busca:
        query = query.filter(OS.numero_os.ilike(f"%{busca}%"))
    ordem = OS.id.desc() if mais_recentes_primeiro else OS.id.asc()
    from oficina.cilia import fora_do_financeiro
    return [o for o in query.order_by(ordem).all() if not fora_do_financeiro(o)]


def calcular_totais(ordens):
    return {
        "quantidade": len(ordens),
        "pecas": sum(o.valor_pecas or 0 for o in ordens),
        "mao_obra": sum(o.valor_mao_obra or 0 for o in ordens),
        "custo_pecas": sum(o.custo_pecas or 0 for o in ordens),
        "orcamento": sum(o.orcamento or 0 for o in ordens),
        "franquia": sum(o.franquia or 0 for o in ordens),
        "contrapartida": sum(o.contrapartida_financeira or 0 for o in ordens),
        "faturado_maxpar": sum(o.valor_faturado_maxpar for o in ordens),
        "total_os": sum(o.valor_total for o in ordens),
    }


def novo_fechamento(ordens, usuario):
    """Cria o objeto de fechamento (sem salvar) com os totais das ordens."""
    totais = calcular_totais(ordens)
    return FechamentoFinanceiro(
        criado_em=datetime.utcnow(),
        criado_por=usuario or "-",
        quantidade_os=totais["quantidade"],
        total_pecas=totais["pecas"],
        total_mao_obra=totais["mao_obra"],
        total_os=totais["total_os"],
        total_custo_pecas=totais["custo_pecas"],
        total_orcamento=totais["orcamento"],
        total_franquia=totais["franquia"],
        total_receber=0,
        total_valor_negociado=totais["total_os"],
        total_contrapartida_financeira=totais["contrapartida"],
        total_faturado_maxpar=totais["faturado_maxpar"],
    )


def item_do_fechamento(os_item, fechamento_id=None):
    """Copia os valores da OS para uma linha do relatorio de fechamento."""
    return FechamentoFinanceiroItem(
        fechamento_id=fechamento_id,
        os_id=os_item.id,
        numero_os=os_item.numero_os,
        cliente=os_item.cliente,
        placa=os_item.placa,
        veiculo=os_item.carro_modelo,
        seguradora=os_item.seguradora,
        status=os_item.status,
        valor_pecas=os_item.valor_pecas or 0,
        valor_mao_obra=os_item.valor_mao_obra or 0,
        custo_pecas=os_item.custo_pecas or 0,
        orcamento=os_item.orcamento or 0,
        franquia=os_item.franquia or 0,
        total_receber=(os_item.total_receber or 0) + (os_item.franquia or 0),
        valor_negociado=os_item.valor_negociado or 0,
        contrapartida_financeira=os_item.contrapartida_financeira or 0,
        faturado_maxpar=os_item.faturado_maxpar or 0,
        valor_os=os_item.valor_total,
    )


def previa_fechamento(ordens, usuario):
    """Fechamento temporario (nao salvo) para gerar o Excel sem zerar o financeiro."""
    fechamento = novo_fechamento(ordens, usuario)
    fechamento.id = 0
    return fechamento, [item_do_fechamento(o) for o in ordens]


def fechar(ordens, usuario):
    """Salva o fechamento, copia as ordens para ele e tira as ordens do financeiro em aberto."""
    fechamento = novo_fechamento(ordens, usuario)
    db.session.add(fechamento)
    db.session.flush()  # gera o id do fechamento

    for os_item in ordens:
        db.session.add(item_do_fechamento(os_item, fechamento.id))
        os_item.fechamento_id = fechamento.id

    db.session.commit()
    return fechamento, itens_do_fechamento(fechamento.id)


def itens_do_fechamento(fechamento_id):
    return (
        FechamentoFinanceiroItem.query.filter_by(fechamento_id=fechamento_id)
        .order_by(FechamentoFinanceiroItem.id.asc())
        .all()
    )


def veiculo_do_item(item):
    """Fechamentos antigos nao guardavam o veiculo; busca na OS original."""
    if getattr(item, "veiculo", None):
        return item.veiculo
    if not getattr(item, "os_id", None):
        return "-"
    os_item = db.session.get(OS, item.os_id)
    return (os_item.carro_modelo if os_item else None) or "-"
