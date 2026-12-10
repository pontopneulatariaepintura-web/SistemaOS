"""Listas fixas usadas nos formularios e no fluxo das OS."""

STATUS_FLOW = ["CRIADA", "VISTORIA", "LIBERADA", "REPARO", "FINALIZADA"]

# Nome exibido na tela para cada status salvo no banco.
STATUS_LABELS = {
    "CRIADA": "Criada",
    "VISTORIA": "Vistoria",
    "LIBERADA": "Liberada",
    "REPARO": "Em reparo",
    "FINALIZADA": "Finalizada",
}

TIPOS_REPARO = ["Pequenos reparos", "Troca de pneu/roda", "Lataria e Pintura", "Parabrisa"]
OPERACOES_OS = ["Venda", "Fornecimento"]
SEGURADORAS = [
    "Porto Seguro", "Tokio", "HDI", "Yellum", "Mapfr", "Zurich", "MaxPar", "Car Glass",
    "Alura", "Allianz", "Youse", "Suhai", "Bradesco", "Itau", "Mithsui", "Santander",
    "Sura", "Loovi", "Conecta", "Pioneira", "Alfa", "Guara", "Potencia BR", "Protefort",
    "Universo AGV", "Particular", "Não informado",
]

CONDICOES_PECA = ["Original", "Peça paralela", "Genérica", "Alternativa", "Similar"]
LADOS_PARA_BRISA = ["Dianteiro", "Traseiro", "Lateral esquerdo", "Lateral direito"]

# Etapa em que a foto foi tirada
TIPOS_FOTO = {"entrada": "Entrada", "preparacao": "Preparação", "finalizado": "Finalizado"}

TIPOS_CHECKLIST = ["Vistoria", "Orçamento"]

NOME_OFICINA = "Ponto do Pneu Lataria e Pintura"
