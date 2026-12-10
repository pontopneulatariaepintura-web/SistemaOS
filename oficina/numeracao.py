"""Numero interno das OS da loja: PP-0001, PP-0002..."""

import re

from extensions import db
from models import OS

PREFIXO = "PP-"
PADRAO = re.compile(r"^PP-(\d+)$")


def _maior_numero():
    maior = 0
    for (numero,) in db.session.query(OS.numero_os).filter(OS.numero_os.like(f"{PREFIXO}%")):
        achado = PADRAO.match(numero or "")
        if achado:
            maior = max(maior, int(achado.group(1)))
    return maior


def formatar(sequencia):
    return f"{PREFIXO}{sequencia:04d}"


def proximo_numero():
    return formatar(_maior_numero() + 1)


class Sequencia:
    """Gera varios numeros seguidos sem consultar o banco a cada um."""

    def __init__(self):
        self.atual = _maior_numero()

    def proximo(self):
        self.atual += 1
        return formatar(self.atual)


def numerar_antigas():
    """Da numero interno as OS que ainda nao tem, pela ordem de entrada.
    O numero antigo vai para numero_anterior. Roda na inicializacao."""
    sem_numero = [o for o in OS.query.all() if not PADRAO.match(o.numero_os or "")]
    if not sem_numero:
        return 0
    sem_numero.sort(key=lambda o: (o.data_entrada is None, o.data_entrada or o.id, o.id))
    sequencia = Sequencia()
    for os_item in sem_numero:
        if not os_item.numero_anterior:
            os_item.numero_anterior = os_item.numero_os
        os_item.numero_os = sequencia.proximo()
    db.session.commit()
    return len(sem_numero)
