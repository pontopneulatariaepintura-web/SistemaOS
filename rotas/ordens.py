"""Ordens de servico: cadastro, lista, edicao, etapas, fotos e impressao."""

from sqlalchemy.orm import selectinload
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from extensions import db
from models import OS, OSFoto
from oficina.constantes import OPERACOES_OS, SEGURADORAS, STATUS_FLOW, STATUS_LABELS, TIPOS_FOTO, TIPOS_REPARO
from oficina.fotos import resposta_foto, salvar_fotos
from oficina.numeracao import proximo_numero
from oficina.seguranca import admin_required, login_required
from oficina.util import parse_date, parse_float

bp = Blueprint("ordens", __name__)

POR_PAGINA = 20  # finalizadas mostradas por vez

CAMPOS_VALOR = [
    "valor_pecas", "valor_mao_obra", "custo_pecas", "orcamento", "franquia",
    "total_receber", "contrapartida_financeira", "faturado_maxpar", "valor_os",
]
CAMPOS_DATA = [
    "data_entrada", "data_vistoria", "data_liberacao_vistoria",
    "data_inicio_reparo", "previsao_entrega", "data_pagamento",
]
TITULOS_ETAPA = {
    "CRIADA": "OS criadas",
    "VISTORIA": "OS em vistoria",
    "LIBERADA": "OS liberadas",
    "REPARO": "OS em reparo",
}
CAMPOS_TEXTO = ["numero_anterior", "cliente", "placa", "seguradora", "carro_modelo",
                "tipo_reparo", "tipo_operacao", "descricao_servico"]


def ler_formulario(form, os_atual=None):
    """Valida o formulario da OS. Retorna (dados, erro)."""
    dados = {campo: (form.get(campo) or "").strip() for campo in CAMPOS_TEXTO}
    dados["placa"] = dados["placa"].upper()
    dados["tipo_operacao"] = dados["tipo_operacao"] or "Venda"

    obrigatorios = ["cliente", "placa", "seguradora", "tipo_reparo"]
    if not all(dados[c] for c in obrigatorios) or not form.get("valor_pecas") or not form.get("valor_mao_obra"):
        return dados, "Preencha todos os campos obrigatórios (marcados com *)."
    seguradora_antiga = os_atual.seguradora if os_atual is not None else None
    if dados["seguradora"] not in SEGURADORAS and dados["seguradora"] != seguradora_antiga:
        return dados, "Selecione uma seguradora da lista."
    if dados["tipo_reparo"] not in TIPOS_REPARO:
        return dados, "Selecione um tipo de reparo da lista."
    if dados["tipo_operacao"] not in OPERACOES_OS:
        return dados, "Selecione venda ou fornecimento."

    try:
        for campo in CAMPOS_VALOR:
            dados[campo] = parse_float(form.get(campo))
    except ValueError:
        return dados, "Há um valor em reais inválido. Use apenas números, como 1500,00."
    if any(dados[c] < 0 for c in CAMPOS_VALOR):
        return dados, "Os valores não podem ser negativos."

    for campo in CAMPOS_DATA:
        dados[campo] = parse_date(form.get(campo))
    dados["veiculo_terceiro"] = form.get("veiculo_terceiro") == "sim"
    dados["valor_negociado"] = dados["valor_os"]
    return dados, None


def os_para_formulario(os_item):
    """Converte a OS salva nos valores que o formulario espera."""
    valores = {campo: getattr(os_item, campo) or "" for campo in CAMPOS_TEXTO}
    valores["numero_os"] = os_item.numero_os
    for campo in CAMPOS_VALOR:
        valores[campo] = f"{getattr(os_item, campo) or 0:.2f}"
    valores["valor_os"] = f"{os_item.valor_os or os_item.valor_negociado or 0:.2f}"
    for campo in CAMPOS_DATA:
        data = getattr(os_item, campo)
        valores[campo] = data.isoformat() if data else ""
    valores["veiculo_terceiro"] = "sim" if os_item.veiculo_terceiro else "nao"
    valores["status"] = os_item.status
    return valores


def _tela_formulario(valores, os_item=None):
    return render_template(
        "ordens/formulario.html",
        valores=valores,
        os=os_item,
        tipos_reparo=TIPOS_REPARO,
        operacoes_os=OPERACOES_OS,
        seguradoras=SEGURADORAS,
        tipos_foto=TIPOS_FOTO,
    )


@bp.route("/nova_os", methods=["GET", "POST"])
@login_required
def nova():
    if request.method == "POST":
        dados, erro = ler_formulario(request.form)
        if erro:
            flash(erro, "danger")
            valores = request.form.to_dict()
            valores["numero_os"] = proximo_numero()
            return _tela_formulario(valores)

        nova_os = OS(**dados, numero_os=proximo_numero(), status="CRIADA", criado_por=session["username"])
        db.session.add(nova_os)
        db.session.commit()
        salvar_fotos(OSFoto, "os_id", nova_os.id, "OS", tipo=request.form.get("tipo_foto"))
        flash(f"OS {nova_os.numero_os} criada.", "success")
        return redirect(url_for("ordens.lista"))

    return _tela_formulario({"tipo_operacao": "Venda", "veiculo_terceiro": "nao", "numero_os": proximo_numero()})


@bp.route("/listar_os")
@login_required
def lista():
    status = request.args.get("status", "").strip().upper()
    busca = (request.args.get("q") or "").strip()
    query = OS.query

    if status:
        if status not in STATUS_FLOW:
            flash("Esse filtro de etapa não existe.", "danger")
            return redirect(url_for("ordens.lista"))
        if status == "FINALIZADA":
            return redirect(url_for("ordens.finalizadas", q=busca or None))
        query = query.filter_by(status=status)
        titulo = TITULOS_ETAPA[status]
        vazio = f"Nenhuma OS na etapa {STATUS_LABELS[status].lower()}."
    else:
        query = query.filter(OS.status != "FINALIZADA")
        titulo = "OS em andamento"
        vazio = "Nenhuma OS em andamento. Crie uma nova OS quando um carro entrar na oficina."

    query = _filtrar_busca(query, busca)
    return render_template(
        "ordens/lista.html",
        os_list=query.options(selectinload(OS.fotos)).order_by(OS.id.desc()).all(),
        titulo=titulo,
        empty_message=vazio if not busca else f"Nenhuma OS encontrada para “{busca}”.",
        status_atual=status,
        busca=busca,
    )


@bp.route("/os_finalizadas")
@login_required
def finalizadas():
    busca = (request.args.get("q") or "").strip()
    limite = min(max(request.args.get("limite", POR_PAGINA, type=int) or POR_PAGINA, POR_PAGINA), 5000)
    query = _filtrar_busca(OS.query.filter_by(status="FINALIZADA"), busca)
    os_list = query.options(selectinload(OS.fotos)).order_by(OS.id.desc()).limit(limite + 1).all()
    return render_template(
        "ordens/lista.html",
        os_list=os_list[:limite],
        mais_link=url_for("ordens.finalizadas", q=busca or None, limite=limite + POR_PAGINA) if len(os_list) > limite else None,
        titulo="OS finalizadas",
        empty_message="Nenhuma OS finalizada ainda." if not busca else f"Nenhuma OS encontrada para “{busca}”.",
        status_atual="FINALIZADA",
        busca=busca,
    )


def _filtrar_busca(query, busca):
    """Pesquisa por numero da OS, placa ou cliente."""
    if not busca:
        return query
    termo = f"%{busca}%"
    return query.filter(db.or_(OS.numero_os.ilike(termo), OS.numero_anterior.ilike(termo), OS.placa.ilike(termo), OS.cliente.ilike(termo)))


@bp.route("/editar_os/<int:id>", methods=["GET", "POST"])
@login_required
def editar(id):
    os_item = db.get_or_404(OS, id)

    if request.method == "POST":
        dados, erro = ler_formulario(request.form, os_atual=os_item)
        if erro:
            flash(erro, "danger")
            valores = request.form.to_dict()
            valores["numero_os"] = os_item.numero_os
            return _tela_formulario(valores, os_item)

        for campo, valor in dados.items():
            setattr(os_item, campo, valor)
        status = request.form.get("status", os_item.status)
        if status in STATUS_FLOW:
            os_item.status = status
        db.session.commit()
        salvar_fotos(OSFoto, "os_id", os_item.id, "OS", tipo=request.form.get("tipo_foto"))
        flash(f"OS {os_item.numero_os} atualizada.", "success")
        return redirect(url_for("ordens.lista"))

    return _tela_formulario(os_para_formulario(os_item), os_item)


@bp.route("/imprimir_os/<int:id>")
@login_required
def imprimir(id):
    return render_template("impressao/os.html", os=db.get_or_404(OS, id))


@bp.route("/excluir_os/<int:id>", methods=["POST"])
@admin_required
def excluir(id):
    os_item = db.get_or_404(OS, id)
    numero = os_item.numero_os
    db.session.delete(os_item)
    db.session.commit()
    flash(f"OS {numero} excluída.", "success")
    return redirect(url_for("ordens.lista"))


@bp.route("/avancar/<int:id>", methods=["POST"])
@login_required
def avancar(id):
    os_item = db.get_or_404(OS, id)
    if os_item.status not in STATUS_FLOW:
        os_item.status = "CRIADA"
    elif os_item.proxima_etapa:
        os_item.status = os_item.proxima_etapa
    db.session.commit()
    flash(f"OS {os_item.numero_os} avançou para {os_item.status_label.lower()}.", "success")
    destino = request.form.get("voltar") or ""
    return redirect(destino if destino.startswith("/") and not destino.startswith("//") else url_for("ordens.lista"))


@bp.route("/os_foto/<int:id>")
@login_required
def foto(id):
    return resposta_foto(db.get_or_404(OSFoto, id))


@bp.route("/os_foto/excluir/<int:id>", methods=["POST"])
@admin_required
def excluir_foto(id):
    foto_os = db.get_or_404(OSFoto, id)
    os_id = foto_os.os_id
    db.session.delete(foto_os)
    db.session.commit()
    flash("Foto removida da OS.", "success")
    return redirect(url_for("ordens.editar", id=os_id))
