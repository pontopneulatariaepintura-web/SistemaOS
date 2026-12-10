"""Tela de importacao de dados (somente administradores)."""

from flask import Blueprint, flash, redirect, render_template, request, url_for

from extensions import db
from models import ImportacaoFoto
from oficina import cilia, copia_banco, importacao
from oficina.seguranca import admin_required

bp = Blueprint("importacao", __name__)


def _base():
    base = (request.form.get("base") or importacao.URL_PADRAO).strip().rstrip("/")
    if not base.startswith("https://"):
        raise ValueError("O endereço precisa começar com https://")
    return base


@bp.route("/importar")
@admin_required
def index():
    return render_template(
        "importacao/index.html",
        base=request.args.get("base") or importacao.URL_PADRAO,
        fila=importacao.situacao_fila(),
        erros=ImportacaoFoto.query.filter_by(status="erro").limit(5).all(),
        continuar=request.args.get("continuar") == "1",
        copia=copia_banco.situacao,
    )


@bp.route("/importar/registros", methods=["POST"])
@admin_required
def registros():
    try:
        resumo = importacao.importar_registros(_base())
    except Exception as erro:  # noqa: BLE001 - mostra qualquer falha na tela
        db.session.rollback()
        flash(f"Não foi possível ler o sistema antigo: {erro}", "danger")
        return redirect(url_for("importacao.index"))
    flash(
        f"Registros importados: {resumo['os']} OS, {resumo['pecas']} peças e {resumo['checklists']} checklists novos. "
        f"{resumo['fotos_na_fila']} fotos na fila para baixar.",
        "success",
    )
    return redirect(url_for("importacao.index", continuar=1 if resumo["fotos_na_fila"] else None))


@bp.route("/importar/fotos", methods=["POST"])
@admin_required
def fotos():
    try:
        base = _base()
    except ValueError as erro:
        flash(str(erro), "danger")
        return redirect(url_for("importacao.index"))
    baixadas, erros = importacao.baixar_lote_fotos(base)
    pendentes = importacao.situacao_fila()["pendente"]
    if pendentes:
        return redirect(url_for("importacao.index", continuar=1, base=base))
    flash(f"Fotos concluídas. Último lote: {baixadas} baixada(s), {erros} com erro.", "success" if not erros else "warning")
    return redirect(url_for("importacao.index", base=base))


@bp.route("/importar/fotos/tentar_de_novo", methods=["POST"])
@admin_required
def tentar_de_novo():
    ImportacaoFoto.query.filter_by(status="erro").update({"status": "pendente", "erro": None})
    db.session.commit()
    return redirect(url_for("importacao.index", continuar=1))


@bp.route("/importar/usuarios", methods=["POST"])
@admin_required
def usuarios():
    arquivo = request.files.get("banco")
    if not arquivo or not arquivo.filename:
        flash("Selecione o arquivo database.db.", "danger")
        return redirect(url_for("importacao.index"))
    try:
        criados, total = importacao.importar_usuarios_sqlite(arquivo)
    except ValueError as erro:
        flash(str(erro), "danger")
        return redirect(url_for("importacao.index"))
    flash(f"{criados} usuário(s) copiados de {total} encontrados. Eles entram com a mesma senha de antes.", "success")
    return redirect(url_for("usuarios.index"))


@bp.route("/importar/cilia", methods=["POST"])
@admin_required
def cilia_texto():
    """Aceita os cartoes do Cilia (cria/atualiza OS) e/ou linhas CILIAVAL (valores)."""
    texto = request.form.get("texto") or ""
    tem_valores = "CILIAVAL|" in texto
    try:
        resumo = cilia.importar(texto, usuario="cilia")
        valores = cilia.aplicar_valores(texto) if tem_valores else None
    except Exception as erro:  # noqa: BLE001
        db.session.rollback()
        flash(f"Não foi possível ler o texto do Cilia: {erro}", "danger")
        return redirect(url_for("importacao.index"))
    if not resumo["lidos"] and not valores:
        flash("Nenhum orçamento encontrado no texto. Copie a lista inteira da tela Orçamentos de Sinistros do Cilia.", "warning")
        return redirect(url_for("importacao.index"))
    partes = []
    if resumo["lidos"]:
        criadas = resumo["criadas"]
        msg = f"{resumo['lidos']} orçamento(s) lidos do Cilia. {len(criadas)} OS criada(s)"
        if criadas:
            msg += f" ({criadas[0]} a {criadas[-1]})" if len(criadas) > 1 else f" ({criadas[0]})"
        if resumo["atualizadas"]:
            msg += f". {len(resumo['atualizadas'])} atualizada(s) com o status novo do Cilia"
        if resumo["ja_existiam"]:
            msg += f". {len(resumo['ja_existiam'])} já estavam no sistema"
        partes.append(msg + ".")
    if valores:
        msg = f"Valores: {valores['lidos']} orçamento(s) lidos, {len(valores['com_valor'])} OS com valores preenchidos."
        if valores["editadas"]:
            msg += f" {len(valores['editadas'])} já tinham valores editados na oficina e não foram alteradas."
        if valores["sem_os"]:
            msg += f" {valores['sem_os']} sem OS correspondente."
        partes.append(msg)
    flash(" ".join(partes), "success")
    if resumo["lidos"]:
        return redirect(url_for("ordens.lista", status="VISTORIA"))
    return redirect(url_for("importacao.index"))
