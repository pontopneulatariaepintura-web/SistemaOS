"""Importa orcamentos de sinistro do Cilia a partir do texto copiado da tela
"Orcamentos de Sinistros" (Ctrl+A, Ctrl+C na lista do Cilia)."""

import re
from datetime import datetime

from extensions import db
from models import OS
from oficina.constantes import SEGURADORAS, TIPOS_REPARO
from oficina.numeracao import Sequencia
from oficina.util import to_float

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


HISTORICO = "cilia-historico"  # criado_por dos orcamentos antigos (ja fechados no Cilia)


def fora_do_financeiro(os_item):
    """Orcamentos antigos do Cilia sao so historico: nao entram no fechamento."""
    return os_item.criado_por == HISTORICO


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


STATUS_FECHADOS = {"analisado", "concluído", "concluido"}


def _cartao(seguradora, placa, sinistro, status, versao, data, orcamento, cliente, responsavel, conclusao):
    placa = (placa or "").upper().replace(" ", "")
    data = (data or "").strip()
    if not RE_PLACA.match(placa) or not RE_DATA.match(data):
        return None
    orcamento = (orcamento or "").strip()
    return {
        "seguradora": seguradora.strip(),
        "placa": placa.replace("-", ""),
        "sinistro": sinistro.strip(),
        "status": status.strip(),
        "versao": versao.strip(),
        "data": datetime.strptime(data, "%d/%m/%Y").date(),
        "orcamento": orcamento,
        "orcamento_id": orcamento.split(".")[0],
        "cliente": cliente.strip(),
        "responsavel": responsavel.strip(),
        "conclusao": conclusao.strip(),
    }


def ler_texto(texto):
    """Aceita o texto copiado da tela do Cilia ou linhas compactas
    "CILIA|seguradora|placa|sinistro|status|versao|data|orcamento|cliente|responsavel|conclusao"."""
    compactas = []
    for linha in (texto or "").splitlines():
        if linha.startswith("CILIA|"):
            partes = linha.split("|")[1:]
            if len(partes) >= 10:
                c = _cartao(*partes[:10])
                if c:
                    compactas.append(c)
    if compactas:
        return compactas
    return _ler_cartoes(texto)


def _ler_cartoes(texto):
    """Le os cartoes da lista do Cilia. Cada cartao tem:
    seguradora, placa, n. sinistro, status, versao, data, '•', prazo,
    'Orçamento: x.y', 'Cliente: ...', 'Responsável: ...', 'Conclusão: ...'."""
    linhas = [l.strip() for l in (texto or "").splitlines() if l.strip()]
    cartoes = []
    for i, linha in enumerate(linhas):
        if not linha.startswith("Orçamento:") or i < 8:
            continue
        seguradora, placa, sinistro, status, versao, data = linhas[i - 8:i - 2]
        extras = {}
        for seguinte in linhas[i + 1:i + 4]:
            for rotulo in ("Cliente:", "Responsável:", "Conclusão:"):
                if seguinte.startswith(rotulo):
                    extras[rotulo] = _valor(seguinte, rotulo)
        c = _cartao(seguradora, placa, sinistro, status, versao, data, _valor(linha, "Orçamento:"),
                    extras.get("Cliente:", ""), extras.get("Responsável:", ""), extras.get("Conclusão:", ""))
        if c:
            cartoes.append(c)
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


RE_MARCA = re.compile(r"Valores do Cilia: [^\n]*")


def _dinheiro(texto):
    return to_float((texto or "").strip(), 0.0)


def _brl(valor):
    return f"R$ {valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _marca(v):
    return (f"Valores do Cilia: mão de obra {_brl(v['mo'])}; peças oficina {_brl(v['pecas_oficina'])}; "
            f"peças seguradora {_brl(v['pecas_seguradora'])}; franquia {_brl(v['franquia'])}; "
            f"total {_brl(v['total'])}.")


def _valores_da_marca(descricao):
    achado = RE_MARCA.search(descricao or "")
    if not achado:
        return None
    numeros = re.findall(r"R\$ ([\d.]+,\d{2})", achado.group(0))
    if len(numeros) != 5:
        return None
    mo, pecas_oficina, _seg, franquia, total = (_dinheiro(n) for n in numeros)
    return (round(pecas_oficina, 2), round(mo, 2), round(total, 2), round(franquia, 2))


def ler_valores(texto):
    """Linhas "CILIAVAL|orcamento|veiculo|mao_obra|pecas_seguradora|pecas_oficina|bruto|franquia|deducao|total"."""
    valores = []
    for linha in (texto or "").splitlines():
        if not linha.startswith("CILIAVAL|"):
            continue
        partes = linha.split("|")[1:]
        if len(partes) < 9 or not partes[0].strip():
            continue
        valores.append({
            "orcamento_id": partes[0].strip().split(".")[0],
            "veiculo": partes[1].strip(),
            "mo": _dinheiro(partes[2]),
            "pecas_seguradora": _dinheiro(partes[3]),
            "pecas_oficina": _dinheiro(partes[4]),
            "franquia": _dinheiro(partes[6]),
            "total": _dinheiro(partes[8]),
        })
    return valores


def aplicar_valores(texto):
    """Preenche modelo e valores das OS que vieram do Cilia. Nao mexe em valores
    que alguem ja editou na OS (so troca se estao zerados ou iguais aos do Cilia)."""
    valores = ler_valores(texto)
    resumo = {"lidos": len(valores), "com_valor": [], "sem_os": 0, "editadas": []}
    if not valores:
        return resumo
    por_origem = {o.origem_id: o for o in OS.query.filter(OS.origem_id.like("cilia-%"))}
    for v in valores:
        os_item = por_origem.get(f"cilia-{v['orcamento_id']}")
        if not os_item:
            resumo["sem_os"] += 1
            continue
        if v["veiculo"] and not (os_item.carro_modelo or "").strip():
            os_item.carro_modelo = v["veiculo"][:120]
        atuais = (round(os_item.valor_pecas or 0, 2), round(os_item.valor_mao_obra or 0, 2),
                  round(os_item.orcamento or 0, 2), round(os_item.franquia or 0, 2))
        livres = atuais == (0, 0, 0, 0) or atuais == _valores_da_marca(os_item.descricao_servico)
        if not livres:
            resumo["editadas"].append(os_item.numero_os)
            continue
        os_item.valor_pecas = v["pecas_oficina"]
        os_item.valor_mao_obra = v["mo"]
        os_item.orcamento = v["total"]
        os_item.franquia = v["franquia"]
        descricao = os_item.descricao_servico or ""
        marca = _marca(v)
        os_item.descricao_servico = RE_MARCA.sub(lambda _: marca, descricao, count=1) if RE_MARCA.search(descricao) \
            else (descricao + "\n" + marca).strip()
        if v["total"] or v["mo"]:
            resumo["com_valor"].append(os_item.numero_os)
    db.session.commit()
    return resumo


def importar(texto, usuario="cilia"):
    """Cria uma OS para cada orcamento novo. Retorna o resumo."""
    cartoes = ler_texto(texto)
    resumo = {"lidos": len(cartoes), "criadas": [], "ja_existiam": [], "atualizadas": []}
    if not cartoes:
        return resumo

    ja_importadas = {o.origem_id: o for o in OS.query.filter(OS.origem_id.like("cilia-%"))}
    abertas_por_placa, todas_por_placa = {}, {}
    for o in OS.query.all():
        chave = (o.placa or "").replace("-", "").upper()
        todas_por_placa.setdefault(chave, []).append(o)
        if o.status != "FINALIZADA":
            abertas_por_placa.setdefault(chave, o)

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
        fechado = c["status"].lower() in STATUS_FECHADOS
        if fechado:
            # Orcamento antigo: se ja ha OS da mesma placa perto dessa data, e a mesma.
            existente = next((o for o in todas_por_placa.get(c["placa"], [])
                              if o.data_entrada and abs((o.data_entrada - c["data"]).days) <= 120), None)
        else:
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
            status="FINALIZADA" if fechado else "VISTORIA",
            data_entrada=c["data"],
            data_vistoria=c["data"] if c["data"] >= hoje and not fechado else None,
            valor_pecas=0, valor_mao_obra=0, custo_pecas=0, orcamento=0, franquia=0,
            total_receber=0, valor_negociado=0, contrapartida_financeira=0,
            faturado_maxpar=0, valor_os=0,
            criado_por=HISTORICO if fechado else usuario,
        )
        db.session.add(nova)
        todas_por_placa.setdefault(c["placa"], []).append(nova)
        resumo["criadas"].append(nova.numero_os)

    db.session.commit()
    return resumo
