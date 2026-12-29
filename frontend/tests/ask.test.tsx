import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { ATLAS, ID } from "./api";

const query = {
  type: "query", cypher: "MATCH (d:Disaster) RETURN d.disaster_id AS disaster_id LIMIT 5", columns: ["municipio", "n", "disaster_id", "mortes"],
  rows: [["Valinhos", 1700, ID, null]], truncated: false, error: null, sources: [{ source_id: "atlas", evidence_class: "declared", coverage: ATLAS }],
};
const answer = { type: "answer", text: "Valinhos, com <b>1.700</b>.", consulted: true, model: "qwen-2" };

let keys: (string | null)[] = [];
function server(events: object[], status = { enabled: true, reachable: true, model: "qwen", key_host: null as string | null }) {
  const bodies: any[] = [];
  keys = [];
  vi.stubGlobal("fetch", async (url: string, init?: RequestInit) => {
    if (url.endsWith("/ask/status")) return new Response(JSON.stringify(status));
    keys.push(new Headers(init!.headers).get("X-AI-Key"));
    bodies.push(JSON.parse(String(init!.body)));
    // Corta o texto no meio de um evento, como a rede faz.
    const text = events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join("");
    const bytes = new TextEncoder().encode(text);
    return new Response(new ReadableStream({
      start(c) { c.enqueue(bytes.slice(0, 25)); c.enqueue(bytes.slice(25)); c.close(); },
    }));
  });
  return bodies;
}
async function askFor(text: string) {
  await userEvent.type(await screen.findByLabelText("Sua pergunta"), `${text}{Enter}`);
}

beforeEach(() => window.history.replaceState(null, "", "/perguntar"));

it("mostra consulta, dados, fonte e resposta marcada como não verificada", async () => {
  server([{ type: "thinking", step: 1 }, query, answer]);
  render(<App />);
  await screen.findByText(/Modelo em uso: qwen/);
  await askFor("Quais?");
  const response = await screen.findByRole("region", { name: "Resposta" });
  expect(response).toHaveTextContent("Não verificado");
  expect(response).toHaveTextContent("gerada por IA (qwen-2)");
  expect(response).toHaveTextContent("Valinhos, com <b>1.700</b>."); // Texto puro, sem HTML.
  const row = screen.getByRole("cell", { name: "Valinhos" }).closest("tr")!;
  expect(row).toHaveTextContent("1.700");
  expect(row).toHaveTextContent("não informado");
  expect(screen.getByRole("link", { name: "Abrir" })).toHaveAttribute("href", `/eventos/${ID}`);
  expect(screen.getByRole("button", { name: /Ver origem/ })).toBeVisible();
  expect(screen.getByText(/01\/01\/1991 a 31\/12\/2025/)).toBeVisible();
  expect(screen.getByText("Declarado", { exact: false, selector: ".badge" })).toBeVisible();
});

it("avisa quando a resposta não usou dados e quando o resultado é vazio ou recusado", async () => {
  server([{ ...query, rows: [] }, { ...query, rows: [], error: "Nó inexistente: X" }, { ...answer, consulted: false }]);
  render(<App />);
  await screen.findByText(/Modelo em uso/);
  await askFor("Quais?");
  expect(await screen.findByText(/não se baseia nos dados/)).toBeVisible();
  expect(screen.getByText(/não prova que nada ocorreu/)).toBeVisible();
  expect(screen.getByText(/não pôde ser executada/)).toBeVisible();
  expect(screen.getByText("Nó inexistente: X")).not.toBeVisible();
  await userEvent.click(screen.getByText("Ver erro"));
  expect(screen.getByText("Nó inexistente: X")).toBeVisible();
});

it("envia as perguntas anteriores e mostra falhas", async () => {
  const bodies = server([answer]);
  render(<App />);
  await screen.findByText(/Modelo em uso/);
  await askFor("Primeira");
  await screen.findByRole("region", { name: "Resposta" });
  await askFor("Segunda");
  expect(bodies[1].history).toEqual([{ question: "Primeira", answer: answer.text }]);
  server([{ type: "error", message: "O servidor de IA não respondeu" }]);
  await askFor("Terceira");
  expect(await screen.findByRole("alert")).toHaveTextContent("não respondeu");
});

it("sem IA configurada, explica e bloqueia o envio", async () => {
  server([], { enabled: false, reachable: false, model: null as never, key_host: null });
  render(<App />);
  expect(await screen.findByText(/não está configurada/)).toBeVisible();
  expect(screen.getByLabelText("Sua pergunta")).toBeDisabled();
});

it("avisa sobre a soma de danos com prejuízos sem depender do modelo", async () => {
  server([{ ...query, cypher: "MATCH (d)-[:HAS_DAMAGE]->(x:Damage) RETURN x.quantity" }, { ...query, cypher: "MATCH (d)-[:HAS_LOSS]->(x) RETURN x.sector" }, answer]);
  render(<App />);
  await screen.findByText(/Modelo em uso/);
  await askFor("Qual o custo total?");
  expect(await screen.findByText(/desconsidere qualquer soma/)).toBeVisible();
});

it("pede a chave do visitante, envia no cabeçalho e não a guarda", async () => {
  const bodies = server([answer], { enabled: true, reachable: true, model: "qwen", key_host: "api.openai.com" });
  render(<App />);
  const field = await screen.findByLabelText("Sua chave de IA (api.openai.com)");
  expect(field).toHaveAttribute("type", "password");
  await askFor("Quais?");
  expect(bodies).toHaveLength(0);
  expect(screen.getByRole("button", { name: "Perguntar" })).toBeDisabled();
  await userEvent.type(field, " sk-visitante ");
  await userEvent.click(screen.getByRole("button", { name: "Perguntar" }));
  await screen.findByRole("region", { name: "Resposta" });
  expect(keys).toEqual(["sk-visitante"]);
  expect(JSON.stringify([bodies, { ...localStorage }, { ...sessionStorage }, document.cookie, location.href])).not.toContain("sk-visitante");
});

it("sem exigência de chave, não mostra o campo nem envia o cabeçalho", async () => {
  server([answer]);
  render(<App />);
  await screen.findByText(/Modelo em uso/);
  expect(screen.queryByLabelText(/Sua chave de IA/)).toBeNull();
  await askFor("Quais?");
  await screen.findByRole("region", { name: "Resposta" });
  expect(keys).toEqual([null]);
});
