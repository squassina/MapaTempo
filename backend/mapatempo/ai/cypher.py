"""Validação do Cypher escrito pelo modelo: só leitura, com limites e só com nomes que existem no grafo.

O PuppyGraph responde vazio, e não com erro, a um nome inexistente. Sem esta conferência, um erro do modelo pareceria
ausência de dados.
"""

import json
import re
from functools import cache

from mapatempo.graph_schema import SCHEMA

MAX_ROWS = 100
MAX_HOPS = 5
MAX_LENGTH = 3000
FORBIDDEN = re.compile(
    r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|LOAD|FOREACH|CALL|ALTER|GRANT|REVOKE|USE)\b", re.IGNORECASE
)
# Aspas simples e duplas com escape, e nomes entre crases.
QUOTED = re.compile(r"'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`[^`]*`", re.DOTALL)
NODE = re.compile(r"\(\s*\w*\s*:\s*(\w+(?:\s*[|:]\s*\w+)*)")
RELATION = re.compile(r"\[\s*\w*\s*:\s*(\w+(?:\s*[|:]+\s*\w+)*)")
PROPERTY = re.compile(r"\b([A-Za-z_]\w*)\.([A-Za-z_]\w*)\b(?!\s*\()")
# Nó ou relação: variável, labels e o filtro entre chaves, como em (t:Territory {name: 'X'}).
PATTERN = re.compile(r"[(\[]\s*(\w*)\s*:\s*(\w+(?:\s*[|:]+\s*\w+)*)[^(){}\[\]]*(?:\{([^{}]*)\})?")
VARIABLE_LENGTH = re.compile(r"\[[^\]]*\*\s*(\d*)\s*(\.\.)?\s*(\d*)[^\]]*\]")
DECLARED = re.compile(r"\(\s*(\w+)\s*:\s*(\w+)")
# Um passo do caminho: nó, relação com seta e o começo do nó seguinte, que também inicia o próximo passo.
STEP = re.compile(
    r"\(\s*(\w*)\s*(?::\s*(\w+))?[^()]*\)\s*(<?)-\s*\[\s*\w*\s*:\s*(\w+)[^\]]*\]\s*-(>?)\s*"
    r"(?=\(\s*(\w*)\s*(?::\s*(\w+))?)"
)
LIMIT = re.compile(r"\bLIMIT\s+(\d+)\s*$", re.IGNORECASE)


class InvalidQuery(ValueError):
    """A mensagem é lida pelo modelo, que tenta corrigir a consulta."""


@cache
def schema() -> dict[str, dict[str, dict[str, str]]]:
    """Labels e relações do grafo, com o tipo de cada propriedade."""
    document = json.loads(SCHEMA.read_text())
    return {
        kind: {item["label"]: {a["name"]: a["type"] for a in item["attribute"]} for item in document[kind]}
        for kind in ("node", "edge")
    }


@cache
def edge_ends() -> dict[str, tuple[str, str]]:
    document = json.loads(SCHEMA.read_text())
    return {e["label"]: (e["fromNodeLabel"], e["toNodeLabel"]) for e in document["edge"]}


def _names(pattern: re.Pattern[str], text: str) -> set[str]:
    return {name for found in pattern.findall(text) for name in re.findall(r"\w+", found)}


def labels_used(query: str) -> set[str]:
    bare = QUOTED.sub("''", query)
    return _names(NODE, bare) | _names(RELATION, bare)


def _check_directions(bare: str) -> None:
    """Uma seta invertida não dá erro no PuppyGraph: devolve vazio, que seria lido como falta de registro."""
    declared = dict(DECLARED.findall(bare))
    for left, left_label, back, relation, forward, right, right_label in STEP.findall(bare):
        start, end = left_label or declared.get(left), right_label or declared.get(right)
        source, target = edge_ends()[relation]
        options = [(source, target), (target, source)]
        if back != forward:  # Com seta em um só sentido.
            options = options[:1] if forward else options[1:]
        if not any((start or a) == a and (end or b) == b for a, b in options):
            raise InvalidQuery(
                f"{relation} liga {source} a {target}. Escreva (a:{source})-[:{relation}]->(b:{target}), "
                f"e não {start or '?'} {'<-' if back else '-'}[{relation}]{'->' if forward else '-'} {end or '?'}."
            )


def _check_owners(bare: str, used: set[str]) -> None:
    """Uma propriedade no lugar errado, como year no nó e não na relação, também devolve vazio no PuppyGraph."""
    known = schema()["node"] | schema()["edge"]
    owners: dict[str, set[str]] = {}
    uses = []
    for variable, names, inline in PATTERN.findall(bare):
        labels = set(re.findall(r"\w+", names))
        if variable:
            owners.setdefault(variable, set()).update(labels)
        uses += [(labels, name) for name in re.findall(r"(\w+)\s*:", inline)]
    uses += [(owners[variable], name) for variable, name in PROPERTY.findall(bare) if variable in owners]
    for labels, name in uses:
        if any(name in known[label] for label in labels):
            continue
        message = f"{name} não é propriedade de {' nem de '.join(sorted(labels))}."
        if places := sorted(label for label in used if name in known[label]):
            message += f" Está em {', '.join(places)}."
            if relation := next((label for label in places if label in schema()["edge"]), None):
                message += f" Dê um nome à relação, como em -[r:{relation}]-, e use r.{name}."
        else:
            message += f" Válidas: {', '.join(sorted({p for label in labels for p in known[label]})) or 'nenhuma'}."
        raise InvalidQuery(message)


def validate(query: str) -> str:
    """Devolve a consulta pronta para executar, com no máximo MAX_ROWS linhas."""
    query = query.strip().removesuffix(";").strip()
    if not query or len(query) > MAX_LENGTH:
        raise InvalidQuery(f"A consulta deve ter de 1 a {MAX_LENGTH} caracteres.")
    bare = QUOTED.sub("''", query)
    if "'" in bare.replace("''", "") or '"' in bare or "`" in bare:
        raise InvalidQuery("Há aspas sem par na consulta.")
    if ";" in bare or "//" in bare or "/*" in bare:
        raise InvalidQuery("Envie uma única consulta, sem ponto e vírgula e sem comentários.")
    if found := FORBIDDEN.search(bare):
        raise InvalidQuery(f"{found[1].upper()} não é permitido: só consultas de leitura com MATCH e RETURN.")
    if not re.match(r"(OPTIONAL\s+)?MATCH\b", bare, re.IGNORECASE) or not re.search(r"\bRETURN\b", bare, re.IGNORECASE):
        raise InvalidQuery("A consulta deve começar com MATCH e terminar com RETURN.")

    known = schema()
    if unknown := sorted(_names(NODE, bare) - known["node"].keys()):
        raise InvalidQuery(f"Nó inexistente: {', '.join(unknown)}. Nós válidos: {', '.join(known['node'])}.")
    if unknown := sorted(_names(RELATION, bare) - known["edge"].keys()):
        raise InvalidQuery(f"Relação inexistente: {', '.join(unknown)}. Relações válidas: {', '.join(known['edge'])}.")
    relations = _names(RELATION, bare)
    # Um nó sem label, como em (d)-[:HAS_DAMAGE]->(x), tem as propriedades das pontas da relação.
    used = _names(NODE, bare) | relations | {end for relation in relations for end in edge_ends()[relation]}
    available = {p for kind in known.values() for label in kind.keys() & used for p in kind[label]}
    if available and (unknown := sorted({name for _, name in PROPERTY.findall(bare)} - available)):
        valid = ", ".join(sorted(available))
        raise InvalidQuery(f"Propriedade inexistente: {', '.join(unknown)}. Válidas aqui: {valid}.")
    _check_owners(bare, used)
    _check_directions(bare)
    for lower, dots, upper in VARIABLE_LENGTH.findall(bare):
        longest = upper if dots else lower
        if not longest or int(longest) > MAX_HOPS:
            raise InvalidQuery(f"Caminhos de tamanho variável precisam de um máximo de até {MAX_HOPS}, como *1..3.")

    if found := LIMIT.search(query):
        return f"{query[: found.start()]}LIMIT {min(int(found[1]), MAX_ROWS)}"
    return f"{query}\nLIMIT {MAX_ROWS}"
