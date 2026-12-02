import { describe, expect, it } from "vitest";
import { filtersToSearch, parseFilters } from "../src/filters";

const today = new Date(2026, 11, 2);

describe("filtros na URL", () => {
  it("usam o último ano civil por padrão", () => {
    expect(parseFilters("", today)).toEqual({ ibge_code: null, start: "2025-01-01", end: "2025-12-31", phenomenon: null });
  });
  it("voltam iguais depois de gravados", () => {
    const filters = { ibge_code: "3550704", start: "2023-02-01", end: "2023-02-28", phenomenon: "Vendavais e Ciclones" };
    expect(parseFilters(filtersToSearch(filters), today)).toEqual(filters);
  });
  it("ignoram valores inválidos", () => {
    expect(parseFilters("?ibge_code=4314902&start=2023-02-01&end=2022-01-01", today)).toEqual(parseFilters("", today));
  });
});
