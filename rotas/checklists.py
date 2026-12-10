"""Checklists de vistoria: registro da chegada do carro, com fotos, e geracao da OS."""

from datetime import date

from sqlalchemy.orm import selectinload
from flask import Blueprint, flash, redirect, render_template, request, session, url_for

from extensions import db
from models import OS, Checklist, ChecklistFoto, OSFoto
from oficina.constantes import SEGURADORAS, TIPOS_CHECKLIST, TIPOS_FOTO, TIPOS_REPARO
from oficina.fotos import resposta_foto, salvar_fotos
from oficina.seguranca import admin_required, login_required
from oficina.util import parse_date, to_float, to_int_or_none

bp = Blueprint("checklists", __name__)

CAMPOS_TEXTO = ["placa", "veiculo", "cliente", "contato", "seguradora", "vistoriador",
                "responsavel_orcamento", "responsavel_lataria", "tipo", "avarias",
                "observacoes", "itens_orcamento"]
CAMPOS_SIM_NAO = ["guinchado", "sensor_chuva", "tem_avaria"]


def _preencher(item, form):
    for campo in CAMPOS_TEXTO:
        setattr(item, campo, (form.get(campo) or "").strip())
    item.placa = item.placa.upper()
    item.tipo = item.tipo if item.tipo in TIPOS_CHECKLIST else "Vistoria"
    for campo in CAMPOS_SIM_NAO:
        setattr(item, campo, form.get(campo) == "sim")
    item.data = parse_date(form.get("data"))
    item.km = to_int_or_none(form.get("km"))
    valor = to_float(form.get("valor_orcamento"), None) if form.get("valor_orcamento") else None
    item.valor_orcamento = valor


def _tela_formulario(item):
    return render_template("checklists/formulario.html", item=item, tipos=TIPOS_CHECKLIST,
                           tipos_foto=TIPOS_FOTO, seguradoras=SEGURADORAS)


@bp.route("/checklists")
@login_required
def index():
    busca = (request.args.get("q") or "").strip()
    query = Checklist.query
    if busca:
        termo = f"%{busca}%"
        query = query.filter(db.or_(Checklist.placa.ilike(termo), Checklist.veiculo.ilike(termo),
                                    Checklist.cliente.ilike(termo)))
    itens = query.options(selectinload(Checklist.fotos)).order_by(Checklist.id.desc()).all()
    ids = {i.os_id for i in itens if i.os_id}
    ordens = {o.id: o for o in OS.query.filter(OS.id.in_(ids))} if ids else {}
    for i in itens:
        i.__dict__["_os"] = ordens.get(i.os_id)
    return render_template("checklists/index.html", itens=itens, busca=busca)


@bp.route("/checklists/novo", methods=["GET", "POST"])
@login_required
def novo():
    if request.method == "POST":
        item = Checklist(criado_por=session.get("username"))
        _preencher(item, request.form)
        if not item.placa and not item.veiculo:
            flash("Informe pelo menos a placa ou o veículo.", "danger")
            return _tela_formulario(item)
        db.session.add(item)
        db.session.commit()
        salvar_fotos(ChecklistFoto, "checklist_id", item.id, "vistoria", tipo=request.form.get("tipo_foto"))
        flash("Checklist salvo.", "success")
        return redirect(url_for("checklists.ver", id=item.id))

    item = Checklist(tipo="Vistoria", data=date.today(), vistoriador=session.get("username"))
    return _tela_formulario(item)


@bp.route("/checklists/<int:id>")
@login_required
def ver(id):
    item = db.get_or_404(Checklist, id)
    return render_template("checklists/ver.html", item=item, tipos_foto=TIPOS_FOTO)


@bp.route("/checklists/<int:id>/imprimir")
@login_required
def imprimir(id):
    return render_template("impressao/checklist.html", item=db.get_or_404(Checklist, id))


@bp.route("/checklists/<int:id>/editar", methods=["GET", "POST"])
@login_required
def editar(id):
    item = db.get_or_404(Checklist, id)
    if request.method == "POST":
        if not (request.form.get("placa") or request.form.get("veiculo") or "").strip():
            flash("Informe pelo menos a placa ou o veículo.", "danger")
            return _tela_formulario(item)
        _preencher(item, request.form)
        db.session.commit()
        salvar_fotos(ChecklistFoto, "checklist_id", item.id, "vistoria", tipo=request.form.get("tipo_foto"))
        flash("Checklist atualizado.", "success")
        return redirect(url_for("checklists.ver", id=item.id))
    return _tela_formulario(item)


@bp.route("/checklists/<int:id>/gerar_os", methods=["POST"])
@login_required
def gerar_os(id):
    item = db.get_or_404(Checklist, id)
    if item.os:
        flash("Este checklist já tem uma OS.", "info")
        return redirect(url_for("ordens.editar", id=item.os.id))

    from oficina.numeracao import proximo_numero
    numero = proximo_numero()
    nova = OS(
        numero_os=numero,
        cliente=item.cliente or "Não informado",
        placa=item.placa,
        carro_modelo=item.veiculo,
        seguradora=item.seguradora if item.seguradora in SEGURADORAS else "Não informado",
        tipo_reparo=TIPOS_REPARO[2] if item.tem_avaria or item.avarias else TIPOS_REPARO[0],
        tipo_operacao="Venda",
        descricao_servico=item.avarias or item.observacoes or "",
        status="VISTORIA",
        data_entrada=item.data,
        data_vistoria=item.data,
        valor_pecas=0,
        valor_mao_obra=0,
        orcamento=item.valor_orcamento or 0,
        checklist_id=item.id,
        criado_por=session.get("username"),
    )
    db.session.add(nova)
    db.session.flush()
    # Copia as fotos da vistoria para a OS
    for foto in item.fotos:
        db.session.add(OSFoto(os_id=nova.id, filename=foto.filename, content_type=foto.content_type,
                              tipo=foto.tipo, data=foto.data))
    item.os_id = nova.id
    db.session.commit()
    flash(f"OS {nova.numero_os} criada a partir do checklist. Complete os valores.", "success")
    return redirect(url_for("ordens.editar", id=nova.id))


@bp.route("/checklists/<int:id>/excluir", methods=["POST"])
@admin_required
def excluir(id):
    item = db.get_or_404(Checklist, id)
    db.session.delete(item)
    db.session.commit()
    flash("Checklist excluído.", "success")
    return redirect(url_for("checklists.index"))


@bp.route("/checklist_foto/<int:id>")
@login_required
def foto(id):
    return resposta_foto(db.get_or_404(ChecklistFoto, id))


@bp.route("/checklist_foto/excluir/<int:id>", methods=["POST"])
@admin_required
def excluir_foto(id):
    foto_item = db.get_or_404(ChecklistFoto, id)
    checklist_id = foto_item.checklist_id
    db.session.delete(foto_item)
    db.session.commit()
    flash("Foto removida do checklist.", "success")
    return redirect(url_for("checklists.editar", id=checklist_id))
