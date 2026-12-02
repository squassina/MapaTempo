import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it } from "vitest";
import { App } from "../src/App";
import { dashboardRoutes, event, ID, mockApi } from "./api";

const ref = { fact_type: "damage", id: ID };
const works = {
  category: "material", item: "Obras de infraestrutura: valor", measure: "amount", quantity: 600000, unit: "BRL", text_value: null,
  amount_corrected: 633484.78, price_base: "2025-12-01", evidence_class: "declared", ref,
};
const loss = { sector: "unspecified", loss_type: "private", amount_nominal: 50000, amount_corrected: null, currency: "BRL", price_base: null, evidence_class: "declared", ref };

beforeEach(() => window.history.replaceState(null, "", `/eventos/${ID}`));

it("mostra valores nominais e corrigidos com data-base, e a janela não é a duração", async () => {
  const calls = mockApi({ ...dashboardRoutes, [`/events/${ID}`]: { ...event, descriptions: {}, damages: [works], losses: [loss] } });
  render(<App />);
  const row = (await screen.findByText("Obras de infraestrutura: valor")).closest("tr")!;
  expect(row).toHaveTextContent("600.000,00");
  expect(row).toHaveTextContent("633.484,78 (base 12/2025)");
  expect(screen.getByText("Não especificado").closest("tr")).toHaveTextContent("não disponível");
  expect(screen.getByText(/Não é a duração do desastre/)).toBeVisible();
  await waitFor(() => expect(calls.some((c) => /weather\/series.*start=2023-02-15&end=2023-02-25/.test(c))).toBe(true));
});

it("sem valores na fonte, diz 'não informado' e nunca zero", async () => {
  mockApi({ ...dashboardRoutes, [`/events/${ID}`]: { ...event, descriptions: {}, damages: [], losses: [] } });
  render(<App />);
  expect(await screen.findAllByText("Não informado na fonte.")).toHaveLength(2);
  expect(document.body).not.toHaveTextContent(/sem danos|R\$ 0/i);
});
