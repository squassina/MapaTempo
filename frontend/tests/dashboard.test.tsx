import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { App } from "../src/App";
import { dashboardRoutes, mockApi } from "./api";

const REFERENCE = "/?ibge_code=3550704&start=2023-02-01&end=2023-02-28";

it("mostra município e período iguais em mapa, métricas, série e tabela", async () => {
  window.history.replaceState(null, "", REFERENCE);
  const calls = mockApi(dashboardRoutes);
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "São Sebastião, 01/02/2023 a 28/02/2023" })).toBeVisible();
  expect(await screen.findByText("56 pessoas")).toBeVisible();
  expect(await screen.findByText(/Pode subestimar muito/)).toHaveTextContent("Estimado");
  for (const route of ["/territories/map", "/dashboard/summary", "/weather/series", "/events", "/alerts"]) {
    const call = calls.find((c) => c.startsWith(`/api/v1${route}`));
    expect(call, route).toContain("start=2023-02-01&end=2023-02-28");
  }
});

it("o fenômeno filtra mapa, métricas e tabela, mas não a série", async () => {
  window.history.replaceState(null, "", REFERENCE);
  const calls = mockApi(dashboardRoutes);
  render(<App />);
  await screen.findByRole("option", { name: "Enxurradas" });
  await screen.findByText("56 pessoas");
  calls.length = 0;
  await userEvent.selectOptions(screen.getByLabelText("Fenômeno"), "Enxurradas");
  await waitFor(() => expect(calls.length).toBeGreaterThanOrEqual(3));
  expect(calls.map((c) => c.split("?")[0]).sort()).toEqual(["/api/v1/dashboard/summary", "/api/v1/events", "/api/v1/territories/map"]);
  expect(calls.every((c) => c.includes("phenomenon=Enxurradas"))).toBe(true);
  expect(window.location.search).toContain("phenomenon=Enxurradas");
});

it("escolhe município pelo teclado e só então consulta a série", async () => {
  const calls = mockApi(dashboardRoutes);
  render(<App />);
  expect(await screen.findByText(/Escolha um município no mapa/)).toBeVisible();
  const input = await screen.findByLabelText("Município");
  await waitFor(() => expect(document.querySelectorAll("#municipalities option")).toHaveLength(2));
  expect(calls.some((c) => c.includes("/weather/series"))).toBe(false);
  await userEvent.type(input, "são sebastião");
  await waitFor(() => expect(calls.some((c) => c.includes("/weather/series?ibge_code=3550704"))).toBe(true));
});

it("falta de cobertura de alertas não vira 'nenhum alerta'", async () => {
  mockApi(dashboardRoutes);
  render(<App />);
  const section = (await screen.findByRole("heading", { name: "Alertas oficiais" })).closest("section")!;
  expect(await within(section).findByText("Sem cobertura da fonte neste período.")).toBeVisible();
  expect(within(section).queryByText(/Nenhum alerta/)).toBeNull();
});

it("uma falha não derruba o restante da tela", async () => {
  mockApi({ ...dashboardRoutes, "/dashboard/summary": new Error("Não foi possível consultar o banco de dados") });
  render(<App />);
  expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível consultar");
  expect(await screen.findByText("Chuvas Intensas", { selector: "td" })).toBeVisible();
});
