import pytest

from mapatempo.ai.chat import INSTRUCTIONS, sources_of
from mapatempo.ai.cypher import InvalidQuery, validate

OK = "MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory) WHERE t.name = 'Ubatuba' RETURN d.typology AS tipo"


def test_limit_is_added_or_capped():
    assert validate(OK).endswith("LIMIT 100")
    assert validate(OK + " LIMIT 5;").endswith("LIMIT 5")
    assert validate(OK + " limit 5000").endswith("LIMIT 100")


@pytest.mark.parametrize(
    "query,reason",
    [
        ("MATCH (d:Disaster) DETACH DELETE d RETURN 1", "DETACH"),
        ("MATCH (d:Disaster) set d.typology = 'x' RETURN d.typology", "SET"),
        ("MATCH (d:Disaster) CALL db.labels() YIELD label RETURN label", "CALL"),
        ("CREATE (d:Disaster) RETURN d.typology", "CREATE"),
        (OK + "; MATCH (t:Territory) RETURN t.name", "única"),
        (OK + " // x", "comentários"),
        ("RETURN 1", "MATCH"),
        ("MATCH (d:Disaster)", "RETURN"),
        ("MATCH (d:Desastre) RETURN d.typology", "Nó inexistente: Desastre"),
        ("MATCH (d:Disaster)-[:LOCATED_IN]->(t:Territory) RETURN t.name", "Relação inexistente: LOCATED_IN"),
        ("MATCH (d:Disaster) RETURN d.end_date", "Propriedade inexistente: end_date"),
        (
            "MATCH (e:EconomicActivity)-[:EXPOSED_TO]->(t:Territory) WHERE e.year = 2021 RETURN e.name",
            r"year não é propriedade de EconomicActivity. Está em EXPOSED_TO. .*\[r:EXPOSED_TO\].* r.year",
        ),
        ("MATCH (d:Disaster)-[:OCCURRED_IN]->(t:Territory) RETURN t.typology", "Está em Disaster"),
        ("MATCH (e:EconomicActivity {year: 2021})-[:EXPOSED_TO]->(t:Territory) RETURN t.name", "Está em EXPOSED_TO"),
        ("MATCH (t:Territory {nome: 'Ubatuba'}) RETURN t.name", "nome não é propriedade de Territory. Válidas: .*name"),
        ("MATCH (n:Territory)-[:OCCURRED_IN]->(d:Disaster) RETURN d.typology", "OCCURRED_IN liga Disaster a Territory"),
        (
            "MATCH (b:Territory {name: 'X'})-[:BORDERS]->(n:Territory) MATCH (n)-[:OCCURRED_IN]->(d:Disaster) "
            "RETURN n.name",
            "OCCURRED_IN liga Disaster a Territory",
        ),
        ("MATCH (t:Territory)<-[:PRODUCES]-(c:Crop) RETURN c.name", "PRODUCES liga Territory a Crop"),
        ("MATCH (d:Disaster)-[:HAS_LOSS]->(x:Damage) RETURN x.item", "HAS_LOSS liga Disaster a EconomicLoss"),
        ("MATCH (a:Territory)-[:BORDERS*]->(b:Territory) RETURN b.name", "tamanho variável"),
        ("MATCH (a:Territory)-[:BORDERS*1..]->(b:Territory) RETURN b.name", "tamanho variável"),
        ("MATCH (a:Territory)-[:BORDERS*1..9]->(b:Territory) RETURN b.name", "tamanho variável"),
        ("MATCH (t:Territory) WHERE t.name = 'x RETURN t.name", "aspas"),
        ("", "caracteres"),
        ("MATCH " + "x" * 4000, "caracteres"),
    ],
)
def test_refused_with_a_reason_the_model_can_use(query, reason):
    with pytest.raises(InvalidQuery, match=reason):
        validate(query)


def test_words_inside_strings_and_valid_paths_are_accepted():
    validate("MATCH (t:Territory) WHERE t.name = 'SET; DELETE // L\\'Oeste' RETURN t.name")
    validate("MATCH (a:Territory)-[:BORDERS*1..3]->(b:Territory) RETURN b.name, count(*) * 2 AS n")
    validate("MATCH (c:Crop)<-[p:PRODUCES]-(t:Territory)<-[:OCCURRED_IN]-(d:Disaster) RETURN c.name, p.year")
    validate("MATCH (t:Territory)-[:OCCURRED_IN]-(d:Disaster) RETURN t.name")
    validate("MATCH (d:Disaster)-[:HAS_DAMAGE|HAS_LOSS]->(x) RETURN d.typology, x.item, x.sector")
    validate("MATCH (e:EconomicActivity)-[r:EXPOSED_TO {year: 2021}]->(t:Territory {name: 'X'}) RETURN r.value_added")
    validate("MATCH (d:Disaster)-[:HAS_DAMAGE]->(x:Damage) WITH d, sum(x.quantity) AS n RETURN d.typology, n")
    validate("MATCH (x:Damage) RETURN x.item AS i UNION MATCH (x:EconomicLoss) RETURN x.sector AS i")


def test_examples_given_to_the_model_are_valid():
    text = INSTRUCTIONS.split("EXEMPLOS:")[1].split("Hoje é")[0]
    examples = [block[block.index("MATCH") :] for block in text.split("\n\n") if "MATCH" in block]
    assert len(examples) == 3
    for example in examples:
        validate(example)


def test_sources_come_from_what_the_query_uses():
    assert sources_of(OK) == [{"source_id": "atlas", "evidence_class": "declared"}]
    assert sources_of("MATCH (t:Territory) RETURN t.name") == [{"source_id": "ibge", "evidence_class": "observed"}]
    weather = "MATCH (w:WeatherObservation)-[:OBSERVED_IN]->(t:Territory) RETURN w.value"
    assert sources_of(weather)[0]["evidence_class"] == "estimated"
