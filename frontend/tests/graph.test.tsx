import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it } from "vitest";
import { App } from "../src/App";
import { ID, mockApi } from "./api";

const chain = {
  association_label: "possível associação",
  window: { from: "2023-02-15", to: "2023-02-25" },
  truncated: false,
  nodes: [
    { id: `Disaster:${ID}`, label: "Disaster", properties: { typology: "Chuvas Intensas", started_on: "2023-02-18", evidence_class: "recognized" } },
    { id: "Territory:3550704", label: "Territory", properties: { name: "São Sebastião" } },
    { id: "EconomicActivity:industry", label: "EconomicActivity", properties: { name: "Indústria" } },
  ],
  edges: [
    { from: `Disaster:${ID}`, to: "Territory:3550704", type: "OCCURRED_IN", properties: {} },
    { from: "EconomicActivity:industry", to: "Territory:3550704", type: "EXPOSED_TO", properties: { edge_id: ID, year: 2021, value_added: 1000, unit: "Mil Reais" } },
  ],
};

beforeEach(() => window.history.replaceState(null, "", `/grafo/${ID}`));

it("rotula como possível associação e permite explorar pela lista", async () => {
  mockApi({ "/graph/evidence-chain": chain, "/territories": [] });
  render(<App />);
  expect(await screen.findByText("Possível associação.")).toBeVisible();
  await userEvent.click(screen.getByRole("button", { name: "Indústria" }));
  expect(screen.getByText("Valor adicionado em 2021")).toBeVisible();
  expect(screen.getByRole("button", { name: "Ver origem: Indústria, 2021" })).toBeVisible();
});

it("expande um nó, junta os vizinhos e informa o corte", async () => {
  const extra = { id: "Crop:1", label: "Crop", properties: { name: "Banana" } };
  mockApi({ "/graph/evidence-chain": chain, "/graph/neighborhood": { ...chain, nodes: [extra], edges: [], truncated: true } });
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Expandir vizinhos" }));
  expect(await screen.findByRole("button", { name: "Banana" })).toBeVisible();
  expect(screen.getByText(/O resultado foi limitado/)).toBeVisible();
});

it("ajusta a janela e mostra a indisponibilidade", async () => {
  const calls = mockApi({ "/graph/evidence-chain": new Error("O serviço de grafo está indisponível") });
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("indisponível");
  await userEvent.clear(screen.getByLabelText("Dias depois do início"));
  await waitFor(() => expect(calls.at(-1)).toContain("days_after=0"));
});

it("mostra a onda por distância da origem e o limite das ilhas", async () => {
  const place = (code: string, name: string, hops: number) => ({ id: `Territory:${code}`, label: "Territory", properties: { name, hops } });
  const calls = mockApi({
    "/graph/evidence-chain": chain,
    "/graph/wave": {
      ...chain,
      nodes: [chain.nodes[0], place("2", "Guarujá", 2), place("3550704", "São Sebastião", 0), place("1", "Bertioga", 1)],
      edges: [chain.edges[0]],
    },
  });
  render(<App />);
  await userEvent.click(screen.getByRole("button", { name: "Onda de desastres" }));
  expect(await screen.findByRole("heading", { name: "3 municípios na onda" })).toBeVisible();
  const rows = screen.getAllByRole("row").slice(1).map((r) => r.textContent);
  expect(rows).toEqual(["São SebastiãoorigemChuvas Intensas, 18/02/2023", "Bertioga1 divisa", "Guarujá2 divisas"]);
  expect(screen.getByText(/Ilhabela/)).toBeVisible();
  await userEvent.click(screen.getByLabelText("Incluir outros fenômenos"));
  await waitFor(() => expect(calls.at(-1)).toContain("any_typology=true"));
  expect(window.location.search).toBe("?ver=onda");
});
