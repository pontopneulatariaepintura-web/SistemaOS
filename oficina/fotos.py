"""Recebe as fotos enviadas nos formularios e guarda no banco."""

import io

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


LADO_MINIATURA = 480


def gerar_miniatura(dados):
    """JPEG pequeno para as listas. Retorna None se nao der para converter."""
    try:
        from PIL import Image, ImageOps
    except ImportError:
        return None
    try:
        with Image.open(io.BytesIO(dados)) as imagem:
            imagem = ImageOps.exif_transpose(imagem)
            imagem.thumbnail((LADO_MINIATURA, LADO_MINIATURA))
            if imagem.mode not in ("RGB", "L"):
                imagem = imagem.convert("RGB")
            saida = io.BytesIO()
            imagem.save(saida, "JPEG", quality=72, optimize=True, progressive=True)
            return saida.getvalue()
    except Exception:  # noqa: BLE001 - imagem estranha: usa a original
        return None


def resposta_foto(foto):
    """Envia a foto. Com ?m=1 envia a miniatura (gerada na primeira vez e guardada)."""
    dados, tipo = None, foto.content_type or "image/jpeg"
    if request.args.get("m") and hasattr(foto, "miniatura"):
        dados = foto.miniatura
        if not dados:
            dados = gerar_miniatura(foto.data)
            if dados:
                foto.miniatura = dados
                db.session.commit()
        if dados:
            tipo = "image/jpeg"
    if not dados:
        dados = foto.data
    resposta = make_response(dados)
    resposta.mimetype = tipo
    # A foto de um id nunca muda: o navegador guarda e nao pede de novo.
    resposta.headers["Cache-Control"] = "private, max-age=31536000, immutable"
    return resposta
