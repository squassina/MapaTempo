"""Valida respostas reais da API contra contracts/openapi.yaml."""

import os
from functools import cache
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator, FormatChecker

DEFAULT = Path(__file__).parents[2] / "specs/001-inteligencia-climatica-sp/contracts/openapi.yaml"


@cache
def contract() -> dict:
    return yaml.safe_load(Path(os.environ.get("CONTRACT_PATH", DEFAULT)).read_text())


def _resolve(node: dict) -> dict:
    while "$ref" in node:
        target = contract()
        for part in node["$ref"].removeprefix("#/").split("/"):
            target = target[part]
        node = target
    return node


def assert_matches(response, path: str, status: int = 200):
    """`path` é a rota como escrita no contrato. Devolve o corpo."""
    assert response.status_code == status, response.text
    declared = _resolve(contract()["paths"][path]["get"]["responses"][str(status)])
    media = response.headers["content-type"].split(";")[0]
    schema = declared["content"][media].get("schema", {})
    body = response.json()
    document = {**schema, "components": contract()["components"]}
    errors = sorted(Draft202012Validator(document, format_checker=FormatChecker()).iter_errors(body), key=str)
    assert not errors, "\n".join(f"{e.json_path}: {e.message}" for e in errors[:5])
    return body
