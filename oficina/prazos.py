"""Avisos de prazo exibidos no painel."""

from datetime import datetime, timedelta

from models import OS

# (titulo, campo de data, status em que o prazo ainda importa)
PRAZOS = [
    ("Vistoria", "data_vistoria", {"CRIADA", "VISTORIA"}),
    ("Reparo", "data_inicio_reparo", {"LIBERADA", "REPARO"}),
    ("Previsão de entrega", "previsao_entrega", {"CRIADA", "VISTORIA", "LIBERADA", "REPARO"}),
]

DIAS_DE_ANTECEDENCIA = 2


def descrever_prazo(dias):
    if dias < 0:
        return f"vencido há {abs(dias)} dia(s)", "danger"
    if dias == 0:
        return "vence hoje", "danger"
    if dias == 1:
        return "vence amanhã", "warning"
    return f"vence em {dias} dias", "warning"


def montar_alertas_prazo(ordens=None):
    hoje = datetime.now().date()
    limite = hoje + timedelta(days=DIAS_DE_ANTECEDENCIA)
    alertas = []

    if ordens is None:
        ordens = OS.query.filter(OS.status != "FINALIZADA").all()
    for os_item in ordens:
        if os_item.status == "FINALIZADA":
            continue
        for titulo, campo, status_validos in PRAZOS:
            if os_item.status not in status_validos:
                continue
            prazo = getattr(os_item, campo)
            if not prazo or prazo > limite:
                continue
            dias = (prazo - hoje).days
            situacao, classe = descrever_prazo(dias)
            alertas.append(
                {"os": os_item, "tipo": titulo, "prazo": prazo, "dias": dias, "situacao": situacao, "classe": classe}
            )

    return sorted(alertas, key=lambda item: (item["prazo"], item["os"].numero_os or ""))
