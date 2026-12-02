import { render, screen } from "@testing-library/react";
import { expect, it } from "vitest";
import { ExposurePanel } from "../src/components/ExposurePanel";
import { coverage, metric, mockApi } from "./api";

const sidra = coverage(null, null, "sidra");
const indicator = (key: string, period: string, value: number | null) =>
  metric({ key, label: key, period, value, value_status: value === null ? "not_available" : "reported", unit: "Mil Reais", coverage: sidra });

it("mostra o ano de cada indicador, avisa diferenças e não troca ausência por zero", async () => {
  const crop = (key: string, value: number | null) => ({ ...indicator(key, "2025", value), dimension: "Banana (cacho)", unit: "ha" });
  mockApi({
    "/exposure/economy": [indicator("PIB", "2023", 1000), indicator("Indústria", "2021", null)],
    "/exposure/agriculture": [crop("planted_area", 10), crop("production", null)],
  });
  render(<ExposurePanel ibgeCode="3550704" />);
  expect(await screen.findByText(/anos de referência diferentes: 2021, 2023/)).toBeVisible();
  expect(screen.getByRole("article", { name: "Indústria" })).toHaveTextContent("Não disponível");
  const row = (await screen.findByText("Banana (cacho)")).closest("tr")!;
  expect(row).toHaveTextContent("10 ha");
  expect(row).toHaveTextContent("Não disponível");
  expect(screen.getByText(/não indica perda/)).toBeVisible();
});
