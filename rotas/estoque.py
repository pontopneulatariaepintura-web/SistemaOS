"""Pecas em estoque: pesquisa por codigo de barras, cadastro, fotos, etiqueta e importacao CSV."""

import csv
from datetime import datetime
from io import StringIO

from sqlalchemy.orm import selectinload
from flask import Blueprint, flash, redirect, render_template, request, url_for

from extensions import db
from models import EstoquePeca, EstoquePecaFoto
from oficina.codigo_barras import code39
from oficina.constantes import CONDICOES_PECA
from oficina.fotos import resposta_foto, salvar_fotos
from oficina.seguranca import admin_required, login_required
from oficina.util import normalizar_coluna, to_float, to_int

bp = Blueprint("estoque", __name__)

LOCAL_PADRAO = "Oficina"

# Nomes de coluna aceitos no CSV (ja normalizados) -> campo da peca
ALIASES_CSV = {
    "nome": "nome", "peca": "nome", "descricao": "nome", "produto": "nome",
    "codigo": "codigo", "codigodebarras": "codigo", "codbarra": "codigo", "barras": "codigo", "sku": "codigo",
    "fornecedor": "fornecedor", "marca": "fornecedor",
    "condicao": "condicao", "estado": "condicao", "tipopeca": "condicao", "originalidade": "condicao",
    "original": "condicao", "originalounao": "condicao",
    "quantidade": "quantidade", "qtd": "quantidade", "estoque": "quantidade",
    "estoqueminimo": "estoque_minimo", "minimo": "estoque_minimo",
    "valorunitario": "valor_unitario", "valor": "valor_unitario", "preco": "valor_unitario",
    "custounitario": "valor_unitario",
    "localizacao": "localizacao", "local": "localizacao",
}


@bp.route("/estoque")
@login_required
def index():
    codigo_lido = (request.args.get("codigo") or "").strip()
    query = EstoquePeca.query
    peca_encontrada = None

    if codigo_lido:
        peca_encontrada = EstoquePeca.query.filter(EstoquePeca.codigo == codigo_lido).first()
        if peca_encontrada:
            query = query.filter(EstoquePeca.id == peca_encontrada.id)
        else:
            termo = f"%{codigo_lido}%"
            query = query.filter(db.or_(EstoquePeca.nome.ilike(termo), EstoquePeca.codigo.ilike(termo)))

    pecas = query.options(selectinload(EstoquePeca.fotos)).order_by(EstoquePeca.nome).all()
    return render_template(
        "estoque/index.html",
        pecas=pecas,
        total_pecas=sum(p.quantidade or 0 for p in pecas),
        valor_total=sum(p.valor_total for p in pecas),
        codigo_lido=codigo_lido,
        peca_encontrada=peca_encontrada,
    )


def _preencher_peca(peca, form):
    peca.nome = form.get("nome", "").strip()
    peca.codigo = form.get("codigo", "").strip()
    peca.fornecedor = form.get("fornecedor", "").strip()
    peca.quantidade = max(to_int(form.get("quantidade")), 0)
    peca.estoque_minimo = max(to_int(form.get("estoque_minimo")), 0)
    peca.valor_unitario = max(to_float(form.get("valor_unitario")), 0)
    peca.condicao = (form.get("condicao") or "Original").strip()
    peca.originalidade = ""
    peca.localizacao = peca.localizacao or LOCAL_PADRAO
    vendido = form.get("vendido") == "sim"
    if vendido and not peca.vendido:
        peca.vendido_em = datetime.now()
    elif not vendido:
        peca.vendido_em = None
    peca.vendido = vendido


def _tela_formulario(peca):
    return render_template("estoque/formulario.html", peca=peca, condicoes=CONDICOES_PECA)


@bp.route("/estoque/nova", methods=["GET", "POST"])
@login_required
def nova():
    peca = EstoquePeca(localizacao=LOCAL_PADRAO, condicao="Original")

    if request.method == "POST":
        _preencher_peca(peca, request.form)
        if not peca.nome:
            flash("Informe o nome da peça.", "danger")
            return _tela_formulario(peca)
        db.session.add(peca)
        db.session.commit()
        salvar_fotos(EstoquePecaFoto, "peca_id", peca.id, "peça")
        if peca.codigo:
            flash("Peça adicionada ao estoque. A etiqueta abriu para impressão.", "success")
            return redirect(url_for("estoque.etiqueta", id=peca.id, auto=1))
        flash("Peça adicionada ao estoque. Cadastre um código para imprimir a etiqueta.", "success")
        return redirect(url_for("estoque.index"))

    peca.nome = (request.args.get("nome") or "").strip()
    peca.codigo = (request.args.get("codigo") or "").strip()
    return _tela_formulario(peca)


@bp.route("/estoque/editar/<int:id>", methods=["GET", "POST"])
@login_required
def editar(id):
    peca = db.get_or_404(EstoquePeca, id)

    if request.method == "POST":
        if not request.form.get("nome", "").strip():
            flash("Informe o nome da peça.", "danger")
            return _tela_formulario(peca)
        _preencher_peca(peca, request.form)
        db.session.commit()
        salvar_fotos(EstoquePecaFoto, "peca_id", peca.id, "peça")
        flash("Peça atualizada.", "success")
        return redirect(url_for("estoque.index"))

    return _tela_formulario(peca)


@bp.route("/estoque/excluir/<int:id>", methods=["POST"])
@admin_required
def excluir(id):
    peca = db.get_or_404(EstoquePeca, id)
    db.session.delete(peca)
    db.session.commit()
    flash("Peça removida do estoque.", "success")
    return redirect(url_for("estoque.index"))


@bp.route("/estoque/zerar", methods=["POST"])
@admin_required
def zerar():
    total_pecas = EstoquePeca.query.count()
    total_fotos = EstoquePecaFoto.query.count()
    EstoquePecaFoto.query.delete(synchronize_session=False)
    EstoquePeca.query.delete(synchronize_session=False)
    db.session.commit()
    flash(f"Estoque zerado: {total_pecas} peça(s) e {total_fotos} foto(s) removidas.", "success")
    return redirect(url_for("estoque.index"))


@bp.route("/estoque/etiqueta/<int:id>")
@login_required
def etiqueta(id):
    peca = db.get_or_404(EstoquePeca, id)
    codigo_original = (peca.codigo or "").strip()
    if not codigo_original:
        flash("Cadastre um código na peça antes de imprimir a etiqueta.", "warning")
        return redirect(url_for("estoque.editar", id=peca.id))

    _, barras, largura = code39(codigo_original)
    return render_template(
        "impressao/etiqueta.html",
        peca=peca,
        codigo_original=codigo_original,
        barras=barras,
        largura_barras=largura,
        data_emissao=datetime.now().strftime("%d/%m/%Y"),
        auto=request.args.get("auto") == "1",
    )


def _ler_csv(conteudo):
    try:
        texto = conteudo.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = conteudo.decode("latin-1", errors="replace")
    try:
        dialeto = csv.Sniffer().sniff(texto[:2048], delimiters=";,")
    except csv.Error:
        class PontoEVirgula(csv.excel):
            delimiter = ";"
        dialeto = PontoEVirgula
    return csv.DictReader(StringIO(texto), dialect=dialeto)


@bp.route("/estoque/importar", methods=["GET", "POST"])
@admin_required
def importar():
    if request.method == "POST":
        arquivo = request.files.get("arquivo")
        if not arquivo or not arquivo.filename:
            flash("Selecione um arquivo CSV para importar.", "danger")
            return redirect(url_for("estoque.importar"))

        criadas = atualizadas = ignoradas = 0
        for linha in _ler_csv(arquivo.read()):
            dados = {}
            for coluna, valor in linha.items():
                campo = ALIASES_CSV.get(normalizar_coluna(coluna))
                if campo:
                    dados[campo] = (valor or "").strip()

            nome, codigo = dados.get("nome", ""), dados.get("codigo", "")
            if not nome and not codigo:
                ignoradas += 1
                continue
            nome = nome or f"Peça {codigo}"

            peca = EstoquePeca.query.filter_by(codigo=codigo).first() if codigo else None
            peca = peca or EstoquePeca.query.filter_by(nome=nome).first()
            if peca:
                atualizadas += 1
            else:
                peca = EstoquePeca()
                db.session.add(peca)
                criadas += 1

            peca.nome = nome
            peca.codigo = codigo
            peca.fornecedor = dados.get("fornecedor", peca.fornecedor or "")
            peca.quantidade = to_int(dados.get("quantidade"))
            peca.estoque_minimo = to_int(dados.get("estoque_minimo"))
            peca.valor_unitario = to_float(dados.get("valor_unitario"))
            peca.localizacao = dados.get("localizacao") or peca.localizacao or LOCAL_PADRAO
            peca.condicao = dados.get("condicao") or peca.condicao or "Original"
            peca.originalidade = ""
            db.session.flush()

        db.session.commit()
        flash(f"Importação concluída: {criadas} peça(s) criada(s), {atualizadas} atualizada(s) e {ignoradas} ignorada(s).", "success")
        return redirect(url_for("estoque.index"))

    return render_template("estoque/importar.html")


@bp.route("/peca_foto/<int:id>")
@login_required
def foto(id):
    return resposta_foto(db.get_or_404(EstoquePecaFoto, id))


@bp.route("/peca_foto/excluir/<int:id>", methods=["POST"])
@admin_required
def excluir_foto(id):
    foto_peca = db.get_or_404(EstoquePecaFoto, id)
    peca_id = foto_peca.peca_id
    db.session.delete(foto_peca)
    db.session.commit()
    flash("Foto removida da peça.", "success")
    return redirect(url_for("estoque.editar", id=peca_id))
