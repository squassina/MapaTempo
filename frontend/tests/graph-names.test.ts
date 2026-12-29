import { expect, it } from "vitest";
import { RELATIONS, TYPES } from "../src/components/GraphView";

type Item = { label: string };
// Com glob, e não import, a imagem de produção compila sem ter este arquivo.
const [schema] = Object.values(import.meta.glob<{ node: Item[]; edge: Item[] }>("../../puppygraph/schema.json", { eager: true, import: "default" }));

it("os nós e as relações do schema do grafo têm nome na interface", () => {
  expect(Object.keys(TYPES).sort()).toEqual(schema!.node.map((n) => n.label).sort());
  // A API junta as relações *_SUPPORTED_BY em uma só.
  const relations = new Set(schema!.edge.map((e) => e.label.replace(/^\w+_SUPPORTED_BY$/, "SUPPORTED_BY")));
  expect(Object.keys(RELATIONS).sort()).toEqual([...relations].sort());
});
