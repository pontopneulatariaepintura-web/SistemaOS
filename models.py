"""Tabelas do banco. Os nomes de tabela e colunas sao os mesmos da versao anterior,
entao o banco atual (SQLite local ou Postgres do Render) continua funcionando."""

from datetime import datetime

from extensions import db
from oficina.constantes import STATUS_FLOW, STATUS_LABELS, TIPOS_FOTO


def calcular_valor_os(valor_os, valor_negociado, valor_pecas, valor_mao_obra):
    """Valor da OS: usa o valor informado; se nao houver, o negociado; senao pecas + mao de obra."""
    if (valor_os or 0) > 0:
        return valor_os
    if (valor_negociado or 0) > 0:
        return valor_negociado
    return (valor_pecas or 0) + (valor_mao_obra or 0)


class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), default="user", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    @property
    def is_admin(self):
        return self.role == "admin"


class OS(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    numero_os = db.Column(db.String(20), unique=True, nullable=False)  # interno: PP-0001
    numero_anterior = db.Column(db.String(60))  # n. antigo / sinistro da seguradora
    cliente = db.Column(db.String(120))
    placa = db.Column(db.String(20))
    seguradora = db.Column(db.String(120))
    carro_modelo = db.Column(db.String(120))
    custo_pecas = db.Column(db.Float, default=0)
    orcamento = db.Column(db.Float, default=0)
    franquia = db.Column(db.Float, default=0)
    veiculo_terceiro = db.Column(db.Boolean, default=False)
    total_receber = db.Column(db.Float, default=0)
    valor_negociado = db.Column(db.Float, default=0)
    contrapartida_financeira = db.Column(db.Float, default=0)
    faturado_maxpar = db.Column(db.Float, default=0)
    valor_os = db.Column(db.Float, default=0)
    tipo_operacao = db.Column(db.String(30))
    descricao_servico = db.Column(db.Text)
    tipo_reparo = db.Column(db.String(60))
    status = db.Column(db.String(30), default="CRIADA")
    data_entrada = db.Column(db.Date)
    data_vistoria = db.Column(db.Date)
    data_liberacao_vistoria = db.Column(db.Date)
    data_inicio_reparo = db.Column(db.Date)
    previsao_entrega = db.Column(db.Date)
    data_pagamento = db.Column(db.Date)
    valor_pecas = db.Column(db.Float, default=0)
    valor_mao_obra = db.Column(db.Float, default=0)
    criado_por = db.Column(db.String(80))
    data_criacao = db.Column(db.DateTime, default=datetime.utcnow)
    ultima_atualizacao = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    fechamento_id = db.Column(db.Integer, db.ForeignKey("fechamento_financeiro.id"))
    checklist_id = db.Column(db.Integer)
    origem_id = db.Column(db.String(40))  # id no sistema antigo (importacao)

    @property
    def valor_total(self):
        return calcular_valor_os(self.valor_os, self.valor_negociado, self.valor_pecas, self.valor_mao_obra)

    @property
    def is_maxpar(self):
        return "maxpar" in (self.seguradora or "").lower().replace(" ", "")

    @property
    def valor_faturado_maxpar(self):
        """So conta como faturado MaxPar se a seguradora for MaxPar."""
        return (self.faturado_maxpar or 0) if self.is_maxpar else 0

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status or "-")

    @property
    def etapa_indice(self):
        return STATUS_FLOW.index(self.status) if self.status in STATUS_FLOW else 0

    @property
    def proxima_etapa(self):
        indice = self.etapa_indice
        if self.status in STATUS_FLOW and indice < len(STATUS_FLOW) - 1:
            return STATUS_FLOW[indice + 1]
        return None


class FechamentoFinanceiro(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    criado_por = db.Column(db.String(80))
    quantidade_os = db.Column(db.Integer, default=0)
    total_pecas = db.Column(db.Float, default=0)
    total_mao_obra = db.Column(db.Float, default=0)
    total_os = db.Column(db.Float, default=0)
    total_custo_pecas = db.Column(db.Float, default=0)
    total_orcamento = db.Column(db.Float, default=0)
    total_franquia = db.Column(db.Float, default=0)
    total_receber = db.Column(db.Float, default=0)
    total_valor_negociado = db.Column(db.Float, default=0)
    total_contrapartida_financeira = db.Column(db.Float, default=0)
    total_faturado_maxpar = db.Column(db.Float, default=0)


class FechamentoFinanceiroItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    fechamento_id = db.Column(db.Integer, db.ForeignKey("fechamento_financeiro.id"), nullable=False)
    os_id = db.Column(db.Integer)
    numero_os = db.Column(db.String(20))
    cliente = db.Column(db.String(120))
    placa = db.Column(db.String(20))
    veiculo = db.Column(db.String(120))
    seguradora = db.Column(db.String(120))
    status = db.Column(db.String(30))
    valor_pecas = db.Column(db.Float, default=0)
    valor_mao_obra = db.Column(db.Float, default=0)
    custo_pecas = db.Column(db.Float, default=0)
    orcamento = db.Column(db.Float, default=0)
    franquia = db.Column(db.Float, default=0)
    total_receber = db.Column(db.Float, default=0)
    valor_negociado = db.Column(db.Float, default=0)
    contrapartida_financeira = db.Column(db.Float, default=0)
    faturado_maxpar = db.Column(db.Float, default=0)
    valor_os = db.Column(db.Float, default=0)

    fechamento = db.relationship(
        "FechamentoFinanceiro",
        backref=db.backref("itens", lazy=True, cascade="all, delete-orphan"),
    )

    @property
    def valor_total(self):
        return calcular_valor_os(self.valor_os, self.valor_negociado, self.valor_pecas, self.valor_mao_obra)

    @property
    def status_label(self):
        return STATUS_LABELS.get(self.status, self.status or "-")


class OSFoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    os_id = db.Column(db.Integer, db.ForeignKey("os.id"), nullable=False)
    filename = db.Column(db.String(255))
    content_type = db.Column(db.String(80), default="image/jpeg")
    # "deferred": a imagem so e carregada do banco quando for exibida,
    # e nao toda vez que a lista de OS e aberta.
    data = db.deferred(db.Column(db.LargeBinary, nullable=False))
    miniatura = db.deferred(db.Column(db.LargeBinary))  # versao pequena para as listas
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    tipo = db.Column(db.String(20))  # entrada, preparacao, finalizado
    origem_url = db.Column(db.String(255))

    @property
    def tipo_label(self):
        return TIPOS_FOTO.get(self.tipo or "", "")

    os = db.relationship(
        "OS",
        backref=db.backref("fotos", lazy=True, cascade="all, delete-orphan", order_by="OSFoto.id"),
    )


class EstoquePeca(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    nome = db.Column(db.String(120), nullable=False)
    codigo = db.Column(db.String(50))
    fornecedor = db.Column(db.String(120))
    quantidade = db.Column(db.Integer, default=0)
    estoque_minimo = db.Column(db.Integer, default=0)
    valor_unitario = db.Column(db.Float, default=0)
    localizacao = db.Column(db.String(120))
    condicao = db.Column(db.String(30))
    originalidade = db.Column(db.String(30))
    vendido = db.Column(db.Boolean, default=False)
    vendido_em = db.Column(db.DateTime)
    origem_id = db.Column(db.String(40))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def condicao_exibicao(self):
        return self.condicao or "Original"

    @property
    def valor_total(self):
        return (self.quantidade or 0) * (self.valor_unitario or 0)

    @property
    def estoque_baixo(self):
        return (self.quantidade or 0) <= (self.estoque_minimo or 0)


class EstoquePecaFoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    peca_id = db.Column(db.Integer, db.ForeignKey("estoque_peca.id"), nullable=False)
    filename = db.Column(db.String(255))
    content_type = db.Column(db.String(80), default="image/jpeg")
    data = db.deferred(db.Column(db.LargeBinary, nullable=False))
    miniatura = db.deferred(db.Column(db.LargeBinary))  # versao pequena para as listas
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    origem_url = db.Column(db.String(255))

    peca = db.relationship(
        "EstoquePeca",
        backref=db.backref("fotos", lazy=True, cascade="all, delete-orphan", order_by="EstoquePecaFoto.id"),
    )


class EstoqueParaBrisa(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    veiculo = db.Column(db.String(120), nullable=False)
    modelo = db.Column(db.String(120))
    ano_inicial = db.Column(db.Integer)
    ano_final = db.Column(db.Integer)
    lado = db.Column(db.String(40), default="Dianteiro")
    codigo = db.Column(db.String(50))
    fornecedor = db.Column(db.String(120))
    quantidade = db.Column(db.Integer, default=0)
    estoque_minimo = db.Column(db.Integer, default=0)
    valor_unitario = db.Column(db.Float, default=0)
    localizacao = db.Column(db.String(120))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    atualizado_em = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def anos(self):
        if self.ano_inicial and self.ano_final:
            return f"{self.ano_inicial} a {self.ano_final}"
        if self.ano_inicial:
            return f"a partir de {self.ano_inicial}"
        if self.ano_final:
            return f"até {self.ano_final}"
        return "-"

    @property
    def descricao(self):
        partes = [self.veiculo]
        if self.modelo:
            partes.append(self.modelo)
        if self.anos != "-":
            partes.append(self.anos)
        return " - ".join(partes)

    @property
    def valor_total(self):
        return (self.quantidade or 0) * (self.valor_unitario or 0)

    @property
    def estoque_baixo(self):
        return (self.quantidade or 0) <= (self.estoque_minimo or 0)


class Checklist(db.Model):
    """Checklist de vistoria feito quando o carro chega na oficina."""

    id = db.Column(db.Integer, primary_key=True)
    placa = db.Column(db.String(20))
    veiculo = db.Column(db.String(120))
    cliente = db.Column(db.String(120))
    contato = db.Column(db.String(120))
    seguradora = db.Column(db.String(120))
    vistoriador = db.Column(db.String(80))
    responsavel_orcamento = db.Column(db.String(80))
    responsavel_lataria = db.Column(db.String(80))
    tipo = db.Column(db.String(30), default="Vistoria")
    data = db.Column(db.Date)
    km = db.Column(db.Integer)
    guinchado = db.Column(db.Boolean, default=False)
    sensor_chuva = db.Column(db.Boolean, default=False)
    tem_avaria = db.Column(db.Boolean, default=False)
    avarias = db.Column(db.Text)
    observacoes = db.Column(db.Text)
    valor_orcamento = db.Column(db.Float)
    itens_orcamento = db.Column(db.Text)  # um item por linha
    os_id = db.Column(db.Integer)
    criado_por = db.Column(db.String(80))
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    origem_id = db.Column(db.String(40))

    fotos = db.relationship(
        "ChecklistFoto", backref="checklist", lazy=True,
        cascade="all, delete-orphan", order_by="ChecklistFoto.id",
    )

    @property
    def os(self):
        if "_os" in self.__dict__:  # ja carregada pela lista (uma consulta so)
            return self.__dict__["_os"]
        return db.session.get(OS, self.os_id) if self.os_id else None


class ChecklistFoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    checklist_id = db.Column(db.Integer, db.ForeignKey("checklist.id"), nullable=False)
    filename = db.Column(db.String(255))
    content_type = db.Column(db.String(80), default="image/jpeg")
    tipo = db.Column(db.String(20), default="entrada")
    data = db.deferred(db.Column(db.LargeBinary, nullable=False))
    miniatura = db.deferred(db.Column(db.LargeBinary))  # versao pequena para as listas
    criado_em = db.Column(db.DateTime, default=datetime.utcnow)
    origem_url = db.Column(db.String(255))

    @property
    def tipo_label(self):
        return TIPOS_FOTO.get(self.tipo or "", "")


class ImportacaoFoto(db.Model):
    """Fila de fotos a baixar do sistema antigo (a importacao e feita em lotes)."""

    id = db.Column(db.Integer, primary_key=True)
    alvo = db.Column(db.String(20), nullable=False)  # os, peca, checklist
    alvo_id = db.Column(db.Integer, nullable=False)
    url = db.Column(db.String(255), nullable=False)
    filename = db.Column(db.String(255))
    tipo = db.Column(db.String(20))
    status = db.Column(db.String(20), default="pendente")  # pendente, ok, erro
    erro = db.Column(db.String(255))
