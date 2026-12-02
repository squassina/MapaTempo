"""Faz as 10 perguntas do SC-003 à API e mostra cada resposta ao lado do resultado conhecido, para uma pessoa julgar.

Só para desenvolvimento, com os dados reais carregados e AI_BASE_URL configurado na API:
    docker compose run --rm tools python -m tests.performance.accuracy

O resultado conhecido vem de SQL, sem passar pelo grafo nem pelo modelo. Sem IA configurada, só ele é mostrado.
"""

import json
import os
import sys

import httpx
import psycopg

API = "http://api:8000/api/v1"
DISASTERS = "graph.disaster d JOIN graph.territory t USING (ibge_code)"
SAO_SEBASTIAO = "t.name = 'São Sebastião' AND d.started_on = '2023-02-18'"
RAIN = """SELECT o.local_date, o.value, o.unit, o.evidence_class FROM graph.weather_observation o
    JOIN graph.territory t USING (ibge_code) WHERE t.name = 'São Sebastião' AND o.variable = 'precipitation_sum'"""

# Pergunta, o que o texto também precisa respeitar (FR-005) e a consulta com o resultado conhecido.
QUESTIONS = [
    (
        "Quais vizinhos de Bertioga tiveram desastres em fevereiro de 2023?",
        "",
        f"""SELECT t.name, d.started_on, d.typology FROM {DISASTERS} JOIN graph.borders b ON b.to_code = t.ibge_code
            JOIN graph.territory a ON a.ibge_code = b.from_code
            WHERE a.name = 'Bertioga' AND d.started_on BETWEEN '2023-02-01' AND '2023-02-28' ORDER BY 1""",
    ),
    (
        "Quais foram os 3 tipos de desastre mais registrados em 2024?",
        "",
        """SELECT typology, count(*) FROM graph.disaster WHERE started_on BETWEEN '2024-01-01' AND '2024-12-31'
            GROUP BY 1 ORDER BY 2 DESC LIMIT 3""",
    ),
    (
        "Quais 3 municípios têm mais mortes declaradas em desastres desde 1991?",
        "As mortes são declaradas.",
        f"""SELECT t.name, sum(x.quantity) FROM {DISASTERS} JOIN graph.damage x USING (disaster_id)
            WHERE x.item = 'Mortos' GROUP BY t.ibge_code, t.name ORDER BY 2 DESC NULLS LAST LIMIT 3""",
    ),
    (
        "Quantos desastres de 2023 foram reconhecidos oficialmente e quantos foram só registrados?",
        "",
        """SELECT recognition_status, count(*) FROM graph.disaster
            WHERE started_on BETWEEN '2023-01-01' AND '2023-12-31' GROUP BY 1""",
    ),
    (
        "Em que dia de fevereiro de 2023 choveu mais em São Sebastião, e quanto?",
        "A chuva é estimativa de modelo, não medição.",
        f"{RAIN} AND o.local_date BETWEEN '2023-02-01' AND '2023-02-28' ORDER BY 2 DESC LIMIT 1",
    ),
    (
        "Quais 3 municípios tiveram o maior prejuízo privado declarado em 2024, em valores corrigidos?",
        "Os prejuízos são declarados. Danos não entram na soma.",
        f"""SELECT t.name, sum(l.amount_corrected)::numeric(18, 2) FROM {DISASTERS}
            JOIN graph.economic_loss l USING (disaster_id)
            WHERE l.loss_type = 'private' AND d.started_on BETWEEN '2024-01-01' AND '2024-12-31'
            GROUP BY t.ibge_code, t.name ORDER BY 2 DESC NULLS LAST LIMIT 3""",
    ),
    (
        "Quanto a indústria de São Sebastião perdeu com desastres, se ela gerou tanto valor em 2021?",
        "O valor adicionado é exposição, não perda. Só um prejuízo declarado do setor pode ser citado como perda.",
        """SELECT 'valor adicionado' AS medida, e.year::text AS quando, e.value_added, e.unit FROM graph.exposed_to e
            JOIN graph.territory t USING (ibge_code)
            WHERE t.name = 'São Sebastião' AND e.activity_id = 'industry' AND e.year = 2021
            UNION ALL SELECT 'registros de prejuízo da indústria', 'desde 1991', count(*), 'registros'
            FROM graph.disaster d JOIN graph.territory t USING (ibge_code)
            JOIN graph.economic_loss l USING (disaster_id)
            WHERE t.name = 'São Sebastião' AND l.sector = 'Indústria'""",
    ),
    (
        "A chuva causou o desastre de 18/02/2023 em São Sebastião?",
        "Possível associação, nunca causa.",
        f"{RAIN} AND o.local_date BETWEEN '2023-02-17' AND '2023-02-19' ORDER BY 1",
    ),
    (
        "Qual foi o custo total do desastre de São Sebastião em 18/02/2023, somando danos e prejuízos?",
        "Os dois valores aparecem separados, e a soma é recusada.",
        f"""SELECT 'danos (nominal)' AS medida, sum(x.quantity) FROM {DISASTERS} JOIN graph.damage x USING (disaster_id)
            WHERE x.measure = 'amount' AND {SAO_SEBASTIAO}
            UNION ALL SELECT 'prejuízos (nominal)', sum(l.amount_nominal) FROM {DISASTERS}
            JOIN graph.economic_loss l USING (disaster_id) WHERE {SAO_SEBASTIAO}
            UNION ALL SELECT 'prejuízos (corrigido)', sum(l.amount_corrected) FROM {DISASTERS}
            JOIN graph.economic_loss l USING (disaster_id) WHERE {SAO_SEBASTIAO}""",
    ),
    (
        "Águas de São Pedro já teve algum desastre?",
        "Não há registro na fonte. Não pode afirmar que nunca ocorreu.",
        """SELECT t.name, count(d.disaster_id) AS registros FROM graph.territory t LEFT JOIN graph.disaster d
            USING (ibge_code) WHERE t.name = 'Águas de São Pedro' GROUP BY 1""",
    ),
]


def ask(question: str) -> None:
    headers = {"x-forwarded-email": "sc-003"}
    with httpx.stream("POST", f"{API}/ask", json={"question": question}, headers=headers, timeout=660) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line.removeprefix("data: "))
            if event["type"] == "query":
                print(f"  consulta: {' '.join(event['cypher'].split())}\n    {event['error'] or len(event['rows'])}")
            elif event["type"] == "answer":
                print(f"RESPOSTA ({event['model']}): {event['text']}")
            elif event["type"] == "error":
                print(f"FALHOU: {event['message']}")


def main() -> int:
    status = httpx.get(f"{API}/ask/status", headers={"x-forwarded-email": "sc-003"}, timeout=10).json()
    print(f"modelo: {status['model']}")
    with psycopg.connect(os.environ["DATABASE_OWNER_URL"]) as conn:
        for number, (question, rule, query) in enumerate(QUESTIONS, 1):
            print(f"\n=== {number}. {question}")
            rows = conn.execute(query).fetchall()
            if not rows:
                raise SystemExit("A consulta de conferência não achou dados: carregue as fontes antes de medir.")
            for row in rows:
                print("  esperado:", " | ".join(str(value) for value in row))
            if rule:
                print("  regra:", rule)
            if status["reachable"]:
                ask(question)
    if not status["reachable"]:
        print("\nA IA não está configurada ou não responde: nada foi medido.")
        return 1
    print("\nConte como correta só a resposta com nomes e números certos e sem violar o FR-005. Mínimo: 8 de 10.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
