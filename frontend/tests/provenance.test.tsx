import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { expect, it } from "vitest";
import { OriginButton, ProvenanceProvider } from "../src/components/ProvenancePanel";
import { ID, mockApi, provenance } from "./api";

const refs = [{ fact_type: "damage", id: ID }, { fact_type: "damage", id: ID.replace("1", "2") }];
const view = (props = {}) => render(<ProvenanceProvider><OriginButton title="Mortes" refs={refs} {...props} /></ProvenanceProvider>);

it("chega ao original em dois cliques e fecha", async () => {
  mockApi({ "/evidence/damage": provenance });
  view();
  await userEvent.click(screen.getByRole("button", { name: "Ver origem: Mortes" }));
  const link = await screen.findByRole("link", { name: "Baixar original" });
  expect(link).toHaveAttribute("href", `/api/v1/raw-records/${ID}`);
  const dialog = screen.getByRole("dialog");
  for (const text of ["Atlas Valores Originais!O123", "DH_MORTOS", "v1.1", "não informado pela fonte", "licença não confirmada"]) expect(dialog).toHaveTextContent(text);
  await userEvent.click(screen.getByRole("button", { name: "Fechar" }));
  expect(screen.queryByRole("dialog")).toBeNull();
});

it("escolhe entre os registros que compõem o valor e informa o corte", async () => {
  const calls = mockApi({ "/evidence/damage": provenance });
  view({ truncated: true });
  await userEvent.click(screen.getByRole("button"));
  expect(await screen.findByText(/só os primeiros 2 registros/)).toBeVisible();
  await userEvent.selectOptions(screen.getByRole("combobox"), "2 de 2");
  expect(calls.at(-1)).toContain(refs[1]!.id);
});

it("não cria link para endereços que não são web", async () => {
  mockApi({ "/evidence/damage": { ...provenance, url: "javascript:alert(1)" } });
  view();
  await userEvent.click(screen.getByRole("button"));
  await screen.findByText("javascript:alert(1)");
  expect(screen.getAllByRole("link")).toHaveLength(1);
});
