"""Importa orcamentos de sinistro do Cilia a partir do texto copiado da tela
"Orcamentos de Sinistros" (Ctrl+A, Ctrl+C na lista do Cilia)."""

import re
from datetime import datetime

from extensions import db
from models import OS
from oficina.constantes import SEGURADORAS, TIPOS_REPARO
from oficina.numeracao import Sequencia

RE_PLACA = re.compile(r"^[A-Z]{3}-?\d[A-Z0-9]\d{2}$")
RE_DATA = re.compile(r"^\d{2}/\d{2}/\d{4}$")

# Nome no Cilia -> nome usado no sistema
APELIDOS = {
    "coonecta": "Conecta",
    "conecta": "Conecta",
    "tokio": "Tokio",
    "yelum": "Yellum",
    "yellum": "Yellum",
    "guara": "Guara",
    "loovi": "Loovi",
    "porto": "Porto Seguro",
    "mapfre": "Mapfr",
    "mitsui": "Mithsui",
    "universo": "Universo AGV",
}


def nome_seguradora(texto):
    simples = (texto or "").lower()
    for chave, nome in APELIDOS.items():
        if chave in simples:
            return nome
    for nome in SEGURADORAS:
        if nome.lower() in simples:
            return nome
    return (texto or "Não informado").strip().title()[:120]


def _valor(linha, rotulo):
    return linha[len(rotulo):].strip() if linha.startswith(rotulo) else ""


def ler_texto(texto):
    """Le os cartoes da lista do Cilia. Cada cartao tem:
    seguradora, placa, n. sinistro, status, versao, data, '•', prazo,
    'Orçamento: x.y', 'Cliente: ...', 'Responsável: ...', 'Conclusão: ...'."""
    linhas = [l.strip() for l in (texto or "").splitlines() if l.strip()]
    cartoes = []
    for i, linha in enumerate(linhas):
        if not linha.startswith("Orçamento:") or i < 8:
            continue
        seguradora, placa, sinistro, status, versao, data = linhas[i - 8:i - 2]
        placa = placa.upper().replace(" ", "")
        if not RE_PLACA.match(placa) or not RE_DATA.match(data):
            continue
        extras = {}
        for seguinte in linhas[i + 1:i + 4]:
            for rotulo in ("Cliente:", "Responsável:", "Conclusão:"):
                if seguinte.startswith(rotulo):
                    extras[rotulo] = _valor(seguinte, rotulo)
        orcamento = _valor(linha, "Orçamento:")
        cartoes.append({
            "seguradora": seguradora,
            "placa": placa.replace("-", ""),
            "sinistro": sinistro,
            "status": status,
            "versao": versao,
            "data": datetime.strptime(data, "%d/%m/%Y").date(),
            "orcamento": orcamento,
            "orcamento_id": orcamento.split(".")[0],
            "cliente": extras.get("Cliente:", ""),
            "responsavel": extras.get("Responsável:", ""),
            "conclusao": extras.get("Conclusão:", ""),
        })
    return cartoes


def _descricao(c):
    return (
        f"Importado do Cilia. Orçamento {c['orcamento']} ({c['versao']}), sinistro {c['sinistro']}.\n"
        f"Status no Cilia: {c['status']}. Conclusão: {c['conclusao'] or '-'}. "
        f"Responsável: {c['responsavel'] or '-'}."
    )


RE_BLOCO = re.compile(r"Importado do Cilia\..*?Responsável: [^\n]*\.", re.S)


def _atualizar_descricao(os_item, c):
    """Troca so o trecho do Cilia na descricao; o resto escrito pela oficina fica."""
    atual = os_item.descricao_servico or ""
    novo = _descricao(c)
    if RE_BLOCO.search(atual):
        trocado = RE_BLOCO.sub(lambda _: novo, atual, count=1)
    else:
        trocado = (atual + "\n\n" + novo).strip()
    if trocado != atual:
        os_item.descricao_servico = trocado
        return True
    return False


def importar(texto, usuario="cilia"):
    """Cria uma OS para cada orcamento novo. Retorna o resumo."""
    cartoes = ler_texto(texto)
    resumo = {"lidos": len(cartoes), "criadas": [], "ja_existiam": [], "atualizadas": []}
    if not cartoes:
        return resumo

    ja_importadas = {o.origem_id: o for o in OS.query.filter(OS.origem_id.like("cilia-%"))}
    abertas_por_placa = {}
    for o in OS.query.filter(OS.status != "FINALIZADA"):
        abertas_por_placa.setdefault((o.placa or "").replace("-", "").upper(), o)

    hoje = datetime.now().date()
    sequencia = Sequencia()
    vistos = set()
    for c in sorted(cartoes, key=lambda c: c["data"]):
        origem = f"cilia-{c['orcamento_id']}"
        if origem in vistos:
            continue
        vistos.add(origem)

        importada = ja_importadas.get(origem)
        if importada:
            if _atualizar_descricao(importada, c):
                resumo["atualizadas"].append(importada.numero_os)
            continue
        existente = abertas_por_placa.get(c["placa"])
        if existente:
            if not existente.numero_anterior:
                existente.numero_anterior = c["sinistro"][:60]
            resumo["ja_existiam"].append(existente.numero_os)
            continue

        nova = OS(
            numero_os=sequencia.proximo(),
            numero_anterior=c["sinistro"][:60],
            origem_id=origem,
            cliente=(c["cliente"] or "Não informado")[:120],
            placa=c["placa"],
            seguradora=nome_seguradora(c["seguradora"]),
            carro_modelo="",
            tipo_reparo=TIPOS_REPARO[2],
            tipo_operacao="Venda",
            descricao_servico=_descricao(c),
            status="VISTORIA",
            data_entrada=c["data"],
            data_vistoria=c["data"] if c["data"] >= hoje else None,
            valor_pecas=0, valor_mao_obra=0, custo_pecas=0, orcamento=0, franquia=0,
            total_receber=0, valor_negociado=0, contrapartida_financeira=0,
            faturado_maxpar=0, valor_os=0,
            criado_por=usuario,
        )
        db.session.add(nova)
        resumo["criadas"].append(nova.numero_os)

    db.session.commit()
    return resumo
