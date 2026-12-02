import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { buildUrl } from "../src/api/client";
import { AsyncState } from "../src/components/AsyncState";
import { EvidenceBadge } from "../src/components/EvidenceBadge";
import { MetricCard } from "../src/components/MetricCard";
import { EVIDENCE, coverageGap, formatDate, formatValue } from "../src/labels";
import { ATLAS, coverage, metric } from "./api";

describe("classes de evidência", () => {
  it("têm texto e ícone próprios", () => {
    const entries = Object.values(EVIDENCE);
    expect(new Set(entries.map((e) => e.label)).size).toBe(7);
    expect(new Set(entries.map((e) => e.icon)).size).toBe(7);
    render(<EvidenceBadge value="estimated" />);
    expect(screen.getByText(/Estimado/)).toBeVisible();
  });
});

describe("estados de consulta", () => {
  const view = (result: object) => render(<AsyncState result={result as never} empty={(d) => (d ? null : "Vazio")}>{(d) => <p>dado {String(d)}</p>}</AsyncState>);
  it("mostra carregamento, erro, vazio e dado", () => {
    view({ loading: true });
    expect(screen.getByRole("status")).toHaveTextContent("Carregando");
    view({ loading: false, error: "Falhou" });
    expect(screen.getByRole("alert")).toHaveTextContent("Falhou");
    view({ loading: false, data: "" });
    expect(screen.getByText("Vazio")).toBeVisible();
    view({ loading: false, data: "x" });
    expect(screen.getByText("dado x")).toBeVisible();
  });
});

describe("métrica", () => {
  it("traz período, unidade, fonte, atualização e data-base", () => {
    render(<MetricCard metric={metric({ label: "Danos", value: 633484.78, unit: "BRL", price_base: "2025-12-01" })} />);
    const card = screen.getByRole("article");
    for (const text of ["633.484,78", "01/02/2023 a 28/02/2023", "Corrigido para 12/2025", "Atlas Digital", "02/12/2026"]) expect(card).toHaveTextContent(text);
  });
  it("não transforma ausência em zero", () => {
    render(<MetricCard metric={metric({ value: null, value_status: "not_available" })} emptyText="Não informado" />);
    expect(screen.getByText("Não informado")).toBeVisible();
    expect(screen.queryByText(/^0/)).toBeNull();
  });
});

describe("formatos", () => {
  it("não deslocam datas e distinguem cobertura parcial", () => {
    expect(formatDate("2023-02-18")).toBe("18/02/2023");
    expect(formatValue(1, "registros")).toBe("1 registro");
    expect(formatValue(1500, "Mil Reais")).toBe("R$ 1.500 mil");
    expect(coverageGap(ATLAS, "2023-01-01", "2023-12-31")).toBeNull();
    expect(coverageGap(ATLAS, "2025-06-01", "2026-06-01")).toMatch(/parcial/);
    expect(coverageGap(coverage(null, null), "2025-06-01", "2026-06-01")).toMatch(/Sem cobertura/);
  });
  it("monta endereços com parâmetros escapados", () => {
    expect(buildUrl("/events/{id}", { id: "a/b" })).toBe("/api/v1/events/a%2Fb");
    expect(buildUrl("/events", { start: "2023-01-01", phenomenon: null })).toBe("/api/v1/events?start=2023-01-01");
  });
});
