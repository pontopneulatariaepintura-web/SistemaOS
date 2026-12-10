"""Gera os arquivos Excel (.xlsx) e Word (.docx) do fechamento financeiro.

Os arquivos sao montados direto em XML (formato Office Open XML), sem
bibliotecas extras, para manter o sistema leve.
"""

from html import escape
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from oficina.constantes import NOME_OFICINA
from oficina.financeiro import veiculo_do_item
from oficina.util import format_brl, format_data_hora

XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
NS_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
NS_DOC_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def _texto(valor):
    return escape(str(valor if valor not in (None, "") else "-"))


def _resumo(fechamento):
    return [
        ("Qtd. OS", fechamento.quantidade_os or 0),
        ("Valor total das OS", float(fechamento.total_os or 0)),
        ("Total da franquia", float(fechamento.total_franquia or 0)),
        ("Total faturado MaxPar", float(fechamento.total_faturado_maxpar or 0)),
        ("Contrapartida financeira", float(fechamento.total_contrapartida_financeira or 0)),
        ("Peças", float(fechamento.total_pecas or 0)),
        ("Mão de obra", float(fechamento.total_mao_obra or 0)),
        ("Custo peças", float(fechamento.total_custo_pecas or 0)),
        ("Orçamento", float(fechamento.total_orcamento or 0)),
    ]


def _cabecalho(fechamento):
    criado = format_data_hora(fechamento.criado_em)
    return (
        f"Relatório de fechamento financeiro #{fechamento.id}",
        f"Gerado em {criado} por {fechamento.criado_por or '-'}",
    )


# ------------------------------------------------------------------ XLSX

ESTILO_NEGRITO = 1
ESTILO_MOEDA = 2


def _coluna_excel(numero):
    nome = ""
    while numero:
        numero, resto = divmod(numero - 1, 26)
        nome = chr(65 + resto) + nome
    return nome


def _celula(linha, coluna, valor, estilo=None):
    ref = f"{_coluna_excel(coluna)}{linha}"
    if isinstance(valor, float):
        estilo = estilo or ESTILO_MOEDA
        return f'<c r="{ref}" s="{estilo}"><v>{valor:.2f}</v></c>'
    attr = f' s="{estilo}"' if estilo else ""
    if isinstance(valor, int) and not isinstance(valor, bool):
        return f'<c r="{ref}"{attr}><v>{valor}</v></c>'
    return f'<c r="{ref}" t="inlineStr"{attr}><is><t>{_texto(valor)}</t></is></c>'


def _linha(numero, valores, negrito=False):
    estilo = ESTILO_NEGRITO if negrito else None
    celulas = "".join(_celula(numero, i + 1, v, estilo) for i, v in enumerate(valores))
    return f'<row r="{numero}">{celulas}</row>'


def _planilha(linhas, larguras):
    cols = "".join(
        f'<col min="{i}" max="{i}" width="{w}" customWidth="1"/>' for i, w in enumerate(larguras, start=1)
    )
    return (
        XML + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        f"<cols>{cols}</cols><sheetData>{''.join(linhas)}</sheetData></worksheet>"
    )


def gerar_xlsx_fechamento(fechamento, itens):
    titulo, subtitulo = _cabecalho(fechamento)
    resumo = [
        _linha(1, [NOME_OFICINA], True),
        _linha(2, [titulo], True),
        _linha(3, [subtitulo]),
        _linha(5, ["Campo", "Valor"], True),
    ]
    resumo += [_linha(n, list(campo)) for n, campo in enumerate(_resumo(fechamento), start=6)]

    ordens = [
        _linha(
            1,
            ["OS", "Cliente", "Placa", "Veículo", "Seguradora", "Status", "Valor da OS",
             "Valor da franquia", "Valor a faturar MaxPar", "Contrapartida financeira"],
            True,
        )
    ]
    for n, item in enumerate(itens, start=2):
        ordens.append(
            _linha(
                n,
                [
                    f"#{item.numero_os}",
                    item.cliente or "-",
                    item.placa or "-",
                    veiculo_do_item(item),
                    item.seguradora or "-",
                    item.status or "-",
                    float(item.valor_total or 0),
                    float(item.franquia or 0),
                    float(item.faturado_maxpar or 0),
                    float(item.contrapartida_financeira or 0),
                ],
            )
        )

    tipos = (
        XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/worksheets/sheet2.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        "</Types>"
    )
    rels = (
        XML + f'<Relationships xmlns="{NS_REL}">'
        f'<Relationship Id="rId1" Type="{NS_DOC_REL}/officeDocument" Target="xl/workbook.xml"/>'
        "</Relationships>"
    )
    workbook = (
        XML + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        f'xmlns:r="{NS_DOC_REL}">'
        '<sheets><sheet name="Resumo" sheetId="1" r:id="rId1"/>'
        '<sheet name="Ordens" sheetId="2" r:id="rId2"/></sheets></workbook>'
    )
    workbook_rels = (
        XML + f'<Relationships xmlns="{NS_REL}">'
        f'<Relationship Id="rId1" Type="{NS_DOC_REL}/worksheet" Target="worksheets/sheet1.xml"/>'
        f'<Relationship Id="rId2" Type="{NS_DOC_REL}/worksheet" Target="worksheets/sheet2.xml"/>'
        f'<Relationship Id="rId3" Type="{NS_DOC_REL}/styles" Target="styles.xml"/>'
        "</Relationships>"
    )
    # Estilos: 0 = normal, 1 = negrito, 2 = moeda (R$ 1.234,56)
    estilos = (
        XML + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<numFmts count="1"><numFmt numFmtId="164" formatCode="&quot;R$&quot; #,##0.00"/></numFmts>'
        '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font>'
        '<font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
        '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
        '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
        '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
        '<cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/>'
        '<xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/>'
        '<xf numFmtId="164" fontId="0" fillId="0" borderId="0" xfId="0" applyNumberFormat="1"/></cellXfs>'
        "</styleSheet>"
    )

    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as arquivo:
        arquivo.writestr("[Content_Types].xml", tipos)
        arquivo.writestr("_rels/.rels", rels)
        arquivo.writestr("xl/workbook.xml", workbook)
        arquivo.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        arquivo.writestr("xl/styles.xml", estilos)
        arquivo.writestr("xl/worksheets/sheet1.xml", _planilha(resumo, [32, 18]))
        arquivo.writestr("xl/worksheets/sheet2.xml", _planilha(ordens, [12, 28, 14, 24, 20, 15, 16, 18, 22, 24]))
    buffer.seek(0)
    return buffer


# ------------------------------------------------------------------ DOCX

def _paragrafo(texto, negrito=False):
    props = "<w:rPr><w:b/></w:rPr>" if negrito else ""
    return f"<w:p><w:r>{props}<w:t>{_texto(texto)}</w:t></w:r></w:p>"


def _tabela(linhas):
    borda = '<w:{0} w:val="single" w:sz="4" w:space="0" w:color="auto"/>'
    bordas = "".join(borda.format(lado) for lado in ("top", "left", "bottom", "right", "insideH", "insideV"))
    props = f'<w:tblPr><w:tblStyle w:val="TableGrid"/><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{bordas}</w:tblBorders></w:tblPr>'
    corpo = ""
    for indice, valores in enumerate(linhas):
        celulas = "".join(
            f'<w:tc><w:tcPr><w:tcW w:w="2400" w:type="dxa"/></w:tcPr>{_paragrafo(v, indice == 0)}</w:tc>'
            for v in valores
        )
        corpo += f"<w:tr>{celulas}</w:tr>"
    return f"<w:tbl>{props}{corpo}</w:tbl>"


def gerar_docx_fechamento(fechamento, itens):
    titulo, subtitulo = _cabecalho(fechamento)
    resumo = [["Campo", "Valor"]] + [
        [campo, valor if isinstance(valor, int) else format_brl(valor)] for campo, valor in _resumo(fechamento)
    ]
    ordens = [["OS", "Cliente", "Placa", "Veículo", "Seguradora", "Status", "Valor OS",
               "Valor da franquia", "Valor a faturar MaxPar"]]
    for item in itens:
        ordens.append([
            f"#{item.numero_os}",
            item.cliente or "-",
            item.placa or "-",
            veiculo_do_item(item),
            item.seguradora or "-",
            item.status or "-",
            format_brl(item.valor_total),
            format_brl(item.franquia),
            format_brl(item.faturado_maxpar),
        ])

    corpo = "".join([
        _paragrafo(NOME_OFICINA, True),
        _paragrafo(titulo, True),
        _paragrafo(subtitulo),
        _paragrafo("Resumo", True),
        _tabela(resumo),
        _paragrafo("Ordens incluídas", True),
        _tabela(ordens),
    ])
    documento = (
        XML + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
        + corpo
        + '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/>'
        '<w:pgMar w:top="1134" w:right="850" w:bottom="1134" w:left="850"/></w:sectPr>'
        "</w:body></w:document>"
    )

    buffer = BytesIO()
    with ZipFile(buffer, "w", ZIP_DEFLATED) as arquivo:
        arquivo.writestr(
            "[Content_Types].xml",
            XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        arquivo.writestr(
            "_rels/.rels",
            XML + f'<Relationships xmlns="{NS_REL}">'
            f'<Relationship Id="rId1" Type="{NS_DOC_REL}/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        )
        arquivo.writestr("word/_rels/document.xml.rels", XML + f'<Relationships xmlns="{NS_REL}"/>')
        arquivo.writestr("word/document.xml", documento)
    buffer.seek(0)
    return buffer
