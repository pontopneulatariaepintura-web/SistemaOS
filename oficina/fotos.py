"""Recebe as fotos enviadas nos formularios e guarda no banco."""

from flask import flash, make_response, request

from extensions import db


def salvar_fotos(modelo, campo_dono, dono_id, nome_item, tipo=None):
    """Salva as imagens do campo 'fotos' do formulario.

    tipo: etapa da foto (entrada, preparacao, finalizado), quando o modelo tiver esse campo.

    modelo: OSFoto ou EstoquePecaFoto; campo_dono: 'os_id' ou 'peca_id'.
    Retorna quantas fotos foram salvas.
    """
    salvas = 0
    recusadas = 0
    for foto in request.files.getlist("fotos"):
        if not foto or not foto.filename:
            continue
        if not (foto.mimetype or "").startswith("image/"):
            recusadas += 1
            continue
        dados = foto.read()
        if not dados:
            continue
        extras = {"tipo": tipo} if tipo and hasattr(modelo, "tipo") else {}
        db.session.add(
            modelo(
                **{campo_dono: dono_id},
                **extras,
                filename=foto.filename,
                content_type=foto.mimetype or "image/jpeg",
                data=dados,
            )
        )
        salvas += 1
    if recusadas:
        flash(f"{recusadas} arquivo(s) não eram imagens e não foram anexados à {nome_item}.", "warning")
    db.session.commit()
    return salvas


def resposta_foto(foto):
    resposta = make_response(foto.data)
    resposta.mimetype = foto.content_type or "image/jpeg"
    # A foto de um id nunca muda, entao o navegador pode guardar em cache.
    resposta.headers["Cache-Control"] = "private, max-age=604800"
    return resposta
