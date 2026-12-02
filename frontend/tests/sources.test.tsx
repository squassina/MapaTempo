import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { App } from "../src/App";
import { AlertList } from "../src/components/AlertList";
import { alert, coverage, mockApi } from "./api";

it("mostra falha, último sucesso e atraso de cada fonte", async () => {
  window.history.replaceState(null, "", "/fontes");
  const base = { last_run_at: "2026-12-02T12:00:00Z", last_success_at: "2026-12-01T12:00:00Z", last_error: null, is_late: false, municipalities_covered: 645, open_issues: 2 };
  mockApi({
    "/data-sources/status": [
      { ...base, source_id: "atlas", name: "Atlas", last_run_status: "succeeded", coverage: coverage("1991-01-01", "2025-12-31") },
      { ...base, source_id: "inmet", name: "INMET", last_run_status: "failed", last_success_at: null, last_error: "Connection reset by peer", is_late: true, coverage: coverage(null, null, "inmet") },
      { ...base, source_id: "open_meteo", name: "Open-Meteo", last_run_status: "partial", coverage: coverage("2023-01-01", "2023-06-01", "open_meteo") },
    ],
  });
  render(<App />);
  const row = async (name: string) => (await screen.findByRole("rowheader", { name })).closest("tr")!;
  expect(await row("INMET")).toHaveTextContent(/Falhou.*Connection reset by peer.*nenhum.*Desatualizada/);
  expect(await row("Atlas")).toHaveTextContent(/Concluída.*Em dia.*01\/01\/1991 a 31\/12\/2025.*645 de 645/);
  expect(await row("Open-Meteo")).toHaveTextContent("parou na cota diária");
});

it("lista alertas com vigência no horário local", async () => {
  mockApi({ "/alerts": { items: [alert], next_cursor: null, coverage: coverage("2026-12-01", "2026-12-02", "inmet"), collected_days: 1, period_days: 1 } });
  render(<AlertList ibgeCode="3550704" start="2026-12-02" end="2026-12-02" />);
  const item = await screen.findByRole("listitem");
  expect(item).toHaveTextContent("Alerta");
  expect(item).toHaveTextContent("02/12/2026, 10:00 a 03/12/2026, 00:00");
});

it("dias sem coleta não viram 'nenhum alerta'", async () => {
  const empty = { items: [], next_cursor: null, coverage: coverage("2026-11-01", "2026-11-10", "inmet") };
  const view = async (collected_days: number, period_days: number) => {
    mockApi({ "/alerts": { ...empty, collected_days, period_days } });
    const { unmount, container } = render(<AlertList ibgeCode={null} start="2026-11-01" end="2026-11-10" />);
    await screen.findByText(/coleta/);
    const text = container.textContent;
    unmount();
    return text;
  };
  expect(await view(0, 10)).toBe("Sem coleta de alertas neste período.");
  expect(await view(2, 10)).toMatch(/nas coletas feitas.*2 de 10 dias.*pode ter havido/);
  expect(await view(10, 10)).toMatch(/Nenhum alerta.*todos os dias/);
});
