import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { messages } from "../src/messages";
import { dashboardRoutes, mockApi } from "./api";

async function open(cookie: string, languages: string[] = []) {
  document.cookie = cookie;
  vi.spyOn(navigator, "languages", "get").mockReturnValue(languages);
  vi.resetModules();
  return { ...(await import("../src/i18n")), ...(await import("../src/labels")), ...(await import("../src/App")) };
}

beforeEach(() => window.history.replaceState(null, "", "/?ibge_code=3550704&start=2023-02-01&end=2023-02-28"));
afterEach(() => {
  vi.restoreAllMocks();
  document.cookie = "lang=pt";
});

it("as traduções usam os mesmos valores inseridos do português", () => {
  const slots = (text: string) => (text.match(/\{\d+\}/g) ?? []).sort();
  for (const [key, translations] of Object.entries(messages)) for (const text of translations) expect(slots(text), key).toEqual(slots(key));
});

it("usa a escolha salva, depois o navegador e por fim português", async () => {
  expect((await open("lang=es", ["en-US"])).language).toBe("es");
  expect((await open("lang=; max-age=0", ["fr-FR", "en-US"])).language).toBe("en");
  expect((await open("lang=; max-age=0", ["fr-FR"])).language).toBe("pt");
});

it("traduz a interface e os textos da API, mas filtra pelo valor original", async () => {
  const calls = mockApi(dashboardRoutes);
  const { App } = await open("lang=en");
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "São Sebastião, 1 Feb 2023 to 28 Feb 2023" })).toBeVisible();
  expect(await screen.findByRole("article", { name: "Declared deaths" })).toHaveTextContent("56 people");
  expect(document.documentElement.lang).toBe("en-GB");
  expect(screen.getByLabelText("Language")).toHaveValue("en");
  await userEvent.selectOptions(screen.getByLabelText("Phenomenon"), await screen.findByRole("option", { name: "Flash floods" }));
  expect(calls.at(-1)).toContain("phenomenon=Enxurradas");
});

it("traduz mensagens com números e mantém o que não conhece", async () => {
  const { tr, formatValue } = await open("lang=es");
  expect(tr("O servidor de IA recusou o pedido (HTTP 500)")).toBe("El servidor de IA rechazó la solicitud (HTTP 500)");
  expect(tr("Geometria tratada como SIRGAS 2000, corrigida se inválida e exibida em WGS 84.")).toMatch(/^Geometría/);
  expect(tr("Texto novo 12 de 2030")).toBe("Texto novo 12 de 2030");
  expect(formatValue(1, "registros")).toBe("1 registro");
  expect(formatValue(1500, "Mil Reais")).toMatch(/^R\$ 1\.?500 mil$/);
});
