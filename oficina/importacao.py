"""Importacao dos dados do sistema antigo (o app feito no ChatGPT).

Funciona em duas etapas, para caber no tempo limite do servidor:
1. registros: busca OS, pecas e checklists e coloca as fotos numa fila;
2. fotos: baixa as fotos da fila aos poucos (um lote por vez).

Rodar de novo nao duplica nada: cada registro guarda o id que tinha no sistema antigo.
"""

from concurrent.futures import ThreadPoolExecutor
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
LIMITE_SEGUNDOS_LOTE = 25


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


def _numero_os_livre(numero, origem_id, usados):
    """Numero da OS sem repetir. usados: {numero_os: origem_id} ja no banco."""
    numero = (numero or "").strip() or f"IMP-{origem_id}"
    candidato, sufixo = numero, 2
    while candidato in usados and usados[candidato] != origem_id:
        candidato = f"{numero}-{sufixo}"
        sufixo += 1
    usados[candidato] = origem_id
    return candidato


def _preencher_checklist(registro, item):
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


def _preencher_os(registro, item):
    registro.cliente = item.get("cliente") or "Não informado"
    registro.placa = (item.get("placa") or "").upper()
    registro.seguradora = _seguradora(item.get("seguradora"))
    registro.carro_modelo = item.get("carroModelo") or ""
    registro.tipo_reparo = item.get("tipoReparo") or TIPOS_REPARO[0]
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


def _preencher_peca(registro, item):
    registro.nome = item.get("nome") or f"Peça {item.get('codigo') or item['id']}"
    registro.codigo = item.get("codigo") or ""
    registro.fornecedor = item.get("marca") or ""
    registro.condicao = item.get("condicao") or "Original"
    registro.quantidade = int(_numero(item.get("quantidade")))
    registro.estoque_minimo = int(_numero(item.get("estoqueMinimo")))
    registro.valor_unitario = _numero(item.get("valorUnitario"))
    registro.vendido = bool(item.get("vendido"))
    registro.vendido_em = _data_hora(item.get("vendidoEm"))


def importar_registros(base):
    """Importa tudo com poucas consultas ao banco (o banco pode estar longe do servidor)."""
    sistema = _json(base, "/api/sistema")
    checklists = _json(base, "/api/checklists").get("checklists", [])
    resumo = {"os": 0, "pecas": 0, "checklists": 0, "fotos_na_fila": 0}

    # Carrega de uma vez o que ja existe
    cl_existentes = {c.origem_id: c for c in Checklist.query.filter(Checklist.origem_id.isnot(None))}
    os_existentes = {o.origem_id: o for o in OS.query.filter(OS.origem_id.isnot(None))}
    pecas_existentes = {p.origem_id: p for p in EstoquePeca.query.filter(EstoquePeca.origem_id.isnot(None))}
    numeros_usados = dict(db.session.query(OS.numero_os, OS.origem_id).all())
    na_fila = {(f.alvo, f.alvo_id, f.url) for f in db.session.query(
        ImportacaoFoto.alvo, ImportacaoFoto.alvo_id, ImportacaoFoto.url)}

    with db.session.no_autoflush:
        pares_cl, pares_os, pares_pecas = [], [], []
        for item in checklists:
            origem = f"cl-{item['id']}"
            registro = cl_existentes.get(origem)
            if not registro:
                registro = Checklist(origem_id=origem, criado_por="importação")
                db.session.add(registro)
                resumo["checklists"] += 1
            _preencher_checklist(registro, item)
            pares_cl.append((registro, item))

        for item in sistema.get("ordens", []):
            origem = f"os-{item['id']}"
            registro = os_existentes.get(origem)
            numero = _numero_os_livre(item.get("numeroOs"), origem, numeros_usados)
            if not registro:
                registro = OS(origem_id=origem, criado_por="importação")
                db.session.add(registro)
                resumo["os"] += 1
            registro.numero_os = numero
            _preencher_os(registro, item)
            pares_os.append((registro, item))

        for item in sistema.get("pecas", []):
            origem = f"peca-{item['id']}"
            registro = pecas_existentes.get(origem)
            if not registro:
                registro = EstoquePeca(origem_id=origem, localizacao="Oficina")
                db.session.add(registro)
                resumo["pecas"] += 1
            _preencher_peca(registro, item)
            pares_pecas.append((registro, item))

    db.session.flush()  # um flush so: gera os ids dos registros novos

    mapa_checklist = {item["id"]: registro for registro, item in pares_cl}
    for registro, item in pares_os:
        checklist = mapa_checklist.get(item.get("checklistId"))
        if checklist:
            registro.checklist_id = checklist.id
            checklist.os_id = registro.id

    def enfileirar(alvo, alvo_id, fotos):
        for foto in fotos or []:
            url = foto.get("url")
            if not url or (alvo, alvo_id, url) in na_fila:
                continue
            na_fila.add((alvo, alvo_id, url))
            db.session.add(ImportacaoFoto(
                alvo=alvo, alvo_id=alvo_id, url=url,
                filename=(foto.get("filename") or "foto.jpg")[:255],
                tipo=TIPO_FOTO.get(foto.get("kind")),
            ))
            resumo["fotos_na_fila"] += 1

    for registro, item in pares_cl:
        enfileirar("checklist", registro.id, item.get("photos"))
    for registro, item in pares_os:
        enfileirar("os", registro.id, item.get("fotos"))
    for registro, item in pares_pecas:
        enfileirar("peca", registro.id, item.get("fotos"))

    db.session.commit()
    return resumo


def baixar_lote_fotos(base, tamanho_lote=12):
    """Baixa fotos pendentes em paralelo, em lotes, ate o limite de tempo.

    Retorna (baixadas, erros).
    """
    inicio = time.monotonic()
    baixadas = erros = 0
    while time.monotonic() - inicio < LIMITE_SEGUNDOS_LOTE:
        lote = (ImportacaoFoto.query.filter_by(status="pendente")
                .order_by(ImportacaoFoto.id).limit(tamanho_lote).all())
        if not lote:
            break

        def baixar(item):
            try:
                dados, tipo_conteudo = _baixar(base.rstrip("/") + item.url, timeout=15)
                if not dados:
                    raise ValueError("arquivo vazio")
                return item, dados, tipo_conteudo, None
            except Exception as erro:  # noqa: BLE001 - registra qualquer falha e segue
                return item, None, None, str(erro)[:250]

        with ThreadPoolExecutor(max_workers=6) as executor:
            resultados = list(executor.map(baixar, lote))

        for item, dados, tipo_conteudo, erro in resultados:
            if erro:
                item.status, item.erro = "erro", erro
                erros += 1
                continue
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
