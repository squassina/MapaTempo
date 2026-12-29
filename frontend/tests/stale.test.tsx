import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { App } from "../src/App";
import { ATLAS, dashboardRoutes, event, ID, mockApi, provenance } from "./api";

const OTHER = "22222222-2222-4222-8222-222222222222";
const territory = (code: string, name: string) => ({ id: `Territory:${code}`, label: "Territory", properties: { name } });
const chain = {
  association_label: "possível associação", window: { from: "2023-02-15", to: "2023-02-25" }, truncated: false, edges: [],
  nodes: [
    { id: `Disaster:${ID}`, label: "Disaster", properties: { typology: "Chuvas Intensas", started_on: "2023-02-18" } },
    territory("3550704", "São Sebastião"), territory("3506359", "Bertioga"),
  ],
};

/** Uma resposta que só chega quando o teste chama `arrive`. */
function late(body: unknown) {
  const { promise, resolve } = Promise.withResolvers<unknown>();
  const arrive = () => act(async () => {
    resolve(body);
    await new Promise((done) => setTimeout(done, 20));
  });
  return { promise, arrive };
}

it("a origem de um município não aparece em outro nó", async () => {
  window.history.replaceState(null, "", `/grafo/${ID}`);
  const first = late([{ ref: { fact_type: "territory", id: ID } }]);
  const calls = mockApi({
    "/graph/evidence-chain": chain, "/evidence": provenance,
    "/territories?query=3550704": first.promise, "/territories?query=3506359": [{ ref: { fact_type: "territory", id: OTHER } }],
  });
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "São Sebastião" }));
  await userEvent.click(screen.getByRole("button", { name: "Bertioga" }));
  await first.arrive();
  await userEvent.click(await screen.findByRole("button", { name: "Ver origem: Bertioga" }));
  expect(calls.at(-1)).toBe(`/api/v1/evidence/territory/${OTHER}`);
});

it("vizinhos pedidos para uma janela não entram na seguinte", async () => {
  window.history.replaceState(null, "", `/grafo/${ID}`);
  const found = late({ ...chain, nodes: [{ id: "Crop:1", label: "Crop", properties: { name: "Banana" } }] });
  const calls = mockApi({ "/graph/evidence-chain": chain, "/graph/neighborhood": found.promise });
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Expandir vizinhos" }));
  await userEvent.clear(screen.getByLabelText("Dias antes do início"));
  await waitFor(() => expect(calls.at(-1)).toContain("days_before=0"));
  await waitFor(() => expect(document.querySelector(".refreshing")).toBeNull());
  await found.arrive();
  expect(screen.queryByRole("button", { name: "Banana" })).toBeNull();
});

it("a página seguinte de um filtro não entra na tabela de outro", async () => {
  const query = "/events?ibge_code=3550704&start=2023-02-01&end=2023-02-28";
  window.history.replaceState(null, "", `/${query.slice(7)}`);
  const page = late({ items: [{ ...event, id: OTHER, municipality: "Ubatuba" }], next_cursor: null, coverage: ATLAS });
  mockApi({
    ...dashboardRoutes,
    [query]: { items: [event], next_cursor: "c1", coverage: ATLAS },
    [`${query}&cursor=c1`]: page.promise,
    [`${query}&phenomenon=Enxurradas`]: { items: [{ ...event, municipality: "Bertioga" }], next_cursor: null, coverage: ATLAS },
  });
  render(<App />);
  await userEvent.click(await screen.findByRole("button", { name: "Carregar mais" }));
  await userEvent.selectOptions(screen.getByLabelText("Fenômeno"), await screen.findByRole("option", { name: "Enxurradas" }));
  expect(await screen.findByRole("cell", { name: "Bertioga" })).toBeVisible();
  await page.arrive();
  expect(screen.queryByRole("cell", { name: "Ubatuba" })).toBeNull();
});
