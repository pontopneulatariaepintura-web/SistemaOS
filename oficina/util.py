"""Conversao de valores de formulario e formatacao para exibicao."""

from datetime import date, datetime
import unicodedata


def parse_date(valor):
    """'2026-12-09' -> date. Valor vazio ou invalido vira None."""
    if not valor:
        return None
    try:
        return datetime.strptime(valor, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_float(valor):
    """Converte numero do formulario. Aceita virgula decimal. Levanta ValueError se invalido."""
    if valor in (None, ""):
        return 0.0
    return float(str(valor).strip().replace(",", "."))


def to_float(valor, padrao=0.0):
    """Converte numero aceitando '1.234,56' ou '1234.56'. Nunca levanta erro."""
    texto = str(valor if valor is not None else "").strip()
    if not texto:
        return padrao
    if "," in texto:
        texto = texto.replace(".", "").replace(",", ".")
    try:
        return float(texto)
    except ValueError:
        return padrao


def to_int(valor, padrao=0):
    """Converte inteiro aceitando '3', '3,0' ou '3.0'. Nunca levanta erro."""
    texto = str(valor if valor is not None else "").strip().replace(",", ".")
    if not texto:
        return padrao
    try:
        return int(float(texto))
    except ValueError:
        return padrao


def to_int_or_none(valor):
    numero = to_int(valor, 0)
    return numero or None


def normalizar_coluna(valor):
    """'Código de barras' -> 'codigodebarras' (para casar colunas do CSV)."""
    texto = unicodedata.normalize("NFKD", str(valor or "")).encode("ascii", "ignore").decode("ascii")
    return "".join(ch for ch in texto.lower().strip() if ch.isalnum())


# ---------- formatacao (tambem registradas como filtros do Jinja) ----------

def format_brl(valor):
    """1234.5 -> 'R$ 1.234,50'"""
    numero = float(valor or 0)
    texto = f"{abs(numero):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"-R$ {texto}" if numero < 0 else f"R$ {texto}"


def format_data(valor, padrao="-"):
    """date/datetime -> '09/12/2026'"""
    if not valor:
        return padrao
    if isinstance(valor, (date, datetime)):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def format_data_hora(valor, padrao="-"):
    if not valor:
        return padrao
    return valor.strftime("%d/%m/%Y %H:%M")


def format_numero(valor):
    """1234 -> '1.234'"""
    return f"{int(valor or 0):,}".replace(",", ".")


def somar(itens, atributo):
    """Soma um atributo de uma lista, tratando valores vazios como zero."""
    return sum((getattr(item, atributo, 0) or 0) for item in itens)
