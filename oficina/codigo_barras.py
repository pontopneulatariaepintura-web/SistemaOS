"""Gera o codigo de barras Code 39 da etiqueta como desenho SVG (nitido na impressao)."""

CODE39_PATTERNS = {
    "0": "nnnwwnwnn", "1": "wnnwnnnnw", "2": "nnwwnnnnw", "3": "wnwwnnnnn", "4": "nnnwwnnnw",
    "5": "wnnwwnnnn", "6": "nnwwwnnnn", "7": "nnnwnnwnw", "8": "wnnwnnwnn", "9": "nnwwnnwnn",
    "A": "wnnnnwnnw", "B": "nnwnnwnnw", "C": "wnwnnwnnn", "D": "nnnnwwnnw", "E": "wnnnwwnnn",
    "F": "nnwnwwnnn", "G": "nnnnnwwnw", "H": "wnnnnwwnn", "I": "nnwnnwwnn", "J": "nnnnwwwnn",
    "K": "wnnnnnnww", "L": "nnwnnnnww", "M": "wnwnnnnwn", "N": "nnnnwnnww", "O": "wnnnwnnwn",
    "P": "nnwnwnnwn", "Q": "nnnnnnwww", "R": "wnnnnnwwn", "S": "nnwnnnwwn", "T": "nnnnwnwwn",
    "U": "wwnnnnnnw", "V": "nwwnnnnnw", "W": "wwwnnnnnn", "X": "nwnnwnnnw", "Y": "wwnnwnnnn",
    "Z": "nwwnwnnnn", "-": "nwnnnnwnw", ".": "wwnnnnwnn", " ": "nwwnnnwnn", "*": "nwnnwnwnn",
    "$": "nwnwnwnnn", "/": "nwnwnnnwn", "+": "nwnnnwnwn", "%": "nnnwnwnwn",
}

LARGURA_FINA = 1
LARGURA_GROSSA = 3


def code39(codigo):
    """Retorna (texto_codificado, barras, largura_total).

    barras = lista de (x, largura) apenas das barras pretas, em "modulos".
    """
    limpo = "".join(ch for ch in str(codigo or "").upper() if ch in CODE39_PATTERNS and ch != "*")
    if not limpo:
        limpo = "SEM CODIGO"

    barras = []
    x = 0
    for caractere in f"*{limpo}*":
        for indice, largura in enumerate(CODE39_PATTERNS[caractere]):
            tamanho = LARGURA_GROSSA if largura == "w" else LARGURA_FINA
            if indice % 2 == 0:  # posicoes pares sao barras pretas
                barras.append((x, tamanho))
            x += tamanho
        x += LARGURA_FINA  # espaco entre caracteres
    return limpo, barras, x
