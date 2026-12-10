"""Importacao dos dados do sistema antigo (o app feito no ChatGPT).

Funciona em duas etapas, para caber no tempo limite do servidor:
1. registros: busca OS, pecas e checklists e coloca as fotos numa fila;
2. fotos: baixa as fotos da fila aos poucos (um lote por vez).

Rodar de novo nao duplica nada: cada registro guarda o id que tinha no sistema antigo.
"""

from datetime import datetime
import json
import sqlite3
import tempfile
import time
import urllib.request

from extensions import db
from models import OS, Checklist, ChecklistFoto, EstoquePeca, EstoquePecaFoto, ImportacaoFoto, OSFoto, User
from oficina.constantes import SEGURADORAS, STATUS_FLOW, TIPOS_REPARO
from oficina.util import parse_date

URL_PADRAO = "https://ponto-pneu-sistemaos.pontopneulatariaepin.chatgpt.site"
CABECALHOS = {"User-Agent": "Mozilla/5.0 (SistemaOS importacao)", "Accept": "application/json, */*"}
TIPO_FOTO = {"initial": "entrada", "preparation": "preparacao", "finalized": "finalizado"}
LIMITE_SEGUNDOS_LOTE = 18


def _baixar(url, timeout=20):
    requisicao = urllib.request.Request(url, headers=CABECALHOS)
    with urllib.request.urlopen(requisicao, timeout=timeout) as resposta:
        return resposta.read(), resposta.headers.get_content_type()


def _json(base, caminho):
    dados, _ = _baixar(base.rstrip("/") + caminho)
    return json.loads(dados.decode("utf-8"))


def _data_hora(valor):
    if not valor:
        return None
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(str(valor)[:19], formato)
        except ValueError:
            continue
    return None


def _seguradora(valor):
    texto = (valor or "").strip()
    if not texto or texto.lower() in ("nao informado", "não informado"):
        return "Não informado"
    for opcao in SEGURADORAS:
        if opcao.lower().replace(" ", "") == texto.lower().replace(" ", ""):
            return opcao
    return texto


def _numero(valor):
    try:
        return float(valor or 0)
    except (TypeError, ValueError):
        return 0.0


def _enfileirar(alvo, alvo_id, fotos):
    novas = 0
    for foto in fotos or []:
        url = foto.get("url")
        if not url:
            continue
        if ImportacaoFoto.query.filter_by(alvo=alvo, alvo_id=alvo_id, url=url).first():
            continue
        db.session.add(ImportacaoFoto(
            alvo=alvo, alvo_id=alvo_id, url=url,
            filename=(foto.get("filename") or "foto.jpg")[:255],
            tipo=TIPO_FOTO.get(foto.get("kind"), None),
        ))
        novas += 1
    return novas


def _numero_os_livre(numero, origem_id):
    numero = (numero or "").strip() or f"IMP-{origem_id}"
    candidato = numero
    sufixo = 2
    while True:
        existente = OS.query.filter_by(numero_os=candidato).first()
        if not existente or existente.origem_id == origem_id:
            return candidato
        candidato = f"{numero}-{sufixo}"
        sufixo += 1


def importar_registros(base):
    sistema = _json(base, "/api/sistema")
    checklists = _json(base, "/api/checklists").get("checklists", [])
    resumo = {"os": 0, "pecas": 0, "checklists": 0, "fotos_na_fila": 0}

    # ---- checklists
    mapa_checklist = {}
    for item in checklists:
        origem = f"cl-{item['id']}"
        registro = Checklist.query.filter_by(origem_id=origem).first()
        if not registro:
            registro = Checklist(origem_id=origem, criado_por="importação")
            db.session.add(registro)
            resumo["checklists"] += 1
        registro.placa = (item.get("plate") or item.get("budgetPlate") or "").upper()
        registro.veiculo = item.get("vehicle") or item.get("budgetVehicle") or ""
        registro.cliente = item.get("customer") or ""
        registro.contato = item.get("contact") or ""
        registro.seguradora = _seguradora(item.get("insurance")) if item.get("insurance") else ""
        registro.vistoriador = item.get("inspector") or ""
        registro.responsavel_orcamento = item.get("budgetResponsible") or ""
        registro.responsavel_lataria = item.get("bodyResponsible") or ""
        registro.tipo = "Orçamento" if (item.get("budgetKind") or "").lower().startswith("or") else "Vistoria"
        criado = _data_hora(item.get("createdAt"))
        registro.data = parse_date(item.get("budgetDate")) or (criado.date() if criado else None)
        registro.criado_em = criado or datetime.utcnow()
        registro.km = item.get("mileage")
        registro.guinchado = bool(item.get("towed"))
        registro.sensor_chuva = bool(item.get("rainSensor"))
        registro.tem_avaria = bool(item.get("hasDamage"))
        registro.avarias = item.get("damageNotes") or ""
        registro.observacoes = item.get("notes") or ""
        centavos = item.get("budgetCents")
        registro.valor_orcamento = centavos / 100 if centavos is not None else None
        itens = item.get("budgetItems") or []
        registro.itens_orcamento = "\n".join(
            " - ".join(str(v) for v in i.values() if v not in (None, "")) if isinstance(i, dict) else str(i)
            for i in itens
        )
        db.session.flush()
        mapa_checklist[item["id"]] = registro
        resumo["fotos_na_fila"] += _enfileirar("checklist", registro.id, item.get("photos"))

    # ---- ordens de servico
    for item in sistema.get("ordens", []):
        origem = f"os-{item['id']}"
        registro = OS.query.filter_by(origem_id=origem).first()
        numero = _numero_os_livre(item.get("numeroOs"), origem)
        if not registro:
            registro = OS(origem_id=origem, numero_os=numero, criado_por="importação")
            db.session.add(registro)
            resumo["os"] += 1
        registro.numero_os = numero
        registro.cliente = item.get("cliente") or "Não informado"
        registro.placa = (item.get("placa") or "").upper()
        registro.seguradora = _seguradora(item.get("seguradora"))
        registro.carro_modelo = item.get("carroModelo") or ""
        registro.tipo_reparo = item.get("tipoReparo") if item.get("tipoReparo") in TIPOS_REPARO else (item.get("tipoReparo") or TIPOS_REPARO[0])
        registro.tipo_operacao = item.get("tipoOperacao") or "Venda"
        registro.descricao_servico = item.get("descricaoServico") or ""
        registro.status = item.get("status") if item.get("status") in STATUS_FLOW else "CRIADA"
        registro.data_entrada = parse_date(item.get("dataEntrada"))
        registro.data_vistoria = parse_date(item.get("dataVistoria"))
        registro.data_inicio_reparo = parse_date(item.get("dataInicioReparo"))
        registro.previsao_entrega = parse_date(item.get("previsaoEntrega"))
        registro.valor_pecas = _numero(item.get("valorPecas"))
        registro.valor_mao_obra = _numero(item.get("valorMaoObra"))
        registro.valor_os = _numero(item.get("valorOs"))
        registro.valor_negociado = registro.valor_os
        registro.franquia = _numero(item.get("franquia"))
        registro.faturado_maxpar = _numero(item.get("valorFaturarMaxpar"))
        for campo in ("custo_pecas", "orcamento", "total_receber", "contrapartida_financeira"):
            if getattr(registro, campo) is None:
                setattr(registro, campo, 0)
        db.session.flush()
        checklist = mapa_checklist.get(item.get("checklistId"))
        if checklist:
            registro.checklist_id = checklist.id
            checklist.os_id = registro.id
        resumo["fotos_na_fila"] += _enfileirar("os", registro.id, item.get("fotos"))

    # ---- pecas
    for item in sistema.get("pecas", []):
        origem = f"peca-{item['id']}"
        registro = EstoquePeca.query.filter_by(origem_id=origem).first()
        if not registro:
            registro = EstoquePeca(origem_id=origem, localizacao="Oficina")
            db.session.add(registro)
            resumo["pecas"] += 1
        registro.nome = item.get("nome") or f"Peça {item.get('codigo') or item['id']}"
        registro.codigo = item.get("codigo") or ""
        registro.fornecedor = item.get("marca") or ""
        registro.condicao = item.get("condicao") or "Original"
        registro.quantidade = int(_numero(item.get("quantidade")))
        registro.estoque_minimo = int(_numero(item.get("estoqueMinimo")))
        registro.valor_unitario = _numero(item.get("valorUnitario"))
        registro.vendido = bool(item.get("vendido"))
        registro.vendido_em = _data_hora(item.get("vendidoEm"))
        db.session.flush()
        resumo["fotos_na_fila"] += _enfileirar("peca", registro.id, item.get("fotos"))

    db.session.commit()
    return resumo


def baixar_lote_fotos(base):
    """Baixa fotos pendentes ate o limite de tempo. Retorna (baixadas, erros)."""
    inicio = time.monotonic()
    baixadas = erros = 0
    while time.monotonic() - inicio < LIMITE_SEGUNDOS_LOTE:
        item = ImportacaoFoto.query.filter_by(status="pendente").order_by(ImportacaoFoto.id).first()
        if not item:
            break
        try:
            dados, tipo_conteudo = _baixar(base.rstrip("/") + item.url, timeout=15)
            if not dados:
                raise ValueError("arquivo vazio")
            comum = {"filename": item.filename, "content_type": tipo_conteudo or "image/jpeg",
                     "data": dados, "origem_url": item.url}
            if item.alvo == "os":
                db.session.add(OSFoto(os_id=item.alvo_id, tipo=item.tipo, **comum))
            elif item.alvo == "peca":
                db.session.add(EstoquePecaFoto(peca_id=item.alvo_id, **comum))
            else:
                db.session.add(ChecklistFoto(checklist_id=item.alvo_id, tipo=item.tipo or "entrada", **comum))
            item.status = "ok"
            baixadas += 1
        except Exception as erro:  # noqa: BLE001 - registra qualquer falha e segue
            db.session.rollback()
            item = db.session.get(ImportacaoFoto, item.id)
            item.status = "erro"
            item.erro = str(erro)[:250]
            erros += 1
        db.session.commit()
    return baixadas, erros


def situacao_fila():
    contagem = dict(
        db.session.query(ImportacaoFoto.status, db.func.count(ImportacaoFoto.id))
        .group_by(ImportacaoFoto.status).all()
    )
    return {"pendente": contagem.get("pendente", 0), "ok": contagem.get("ok", 0), "erro": contagem.get("erro", 0)}


def importar_usuarios_sqlite(arquivo):
    """Copia os usuarios (com as senhas criptografadas) de um database.db do sistema local."""
    with tempfile.NamedTemporaryFile(suffix=".db") as temporario:
        arquivo.save(temporario.name)
        try:
            conexao = sqlite3.connect(temporario.name)
            linhas = conexao.execute("SELECT username, password, role, created_at FROM user").fetchall()
            conexao.close()
        except sqlite3.DatabaseError as erro:
            raise ValueError("O arquivo enviado não é o banco do sistema (database.db).") from erro

    criados = 0
    for username, senha_hash, perfil, criado in linhas:
        if not username or User.query.filter_by(username=username).first():
            continue
        db.session.add(User(username=username, password=senha_hash, role=perfil or "user",
                            created_at=_data_hora(criado) or datetime.utcnow()))
        criados += 1
    db.session.commit()
    return criados, len(linhas)
