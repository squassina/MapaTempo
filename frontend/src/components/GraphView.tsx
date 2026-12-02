import { useMemo } from "react";
import type { Graph } from "../api/client";
import { formatDate, formatNumber, VARIABLES } from "../labels";
import { Chart, token } from "./Chart";

export type Node = Graph["nodes"][number];
export type Edge = Graph["edges"][number];

/** Cor por grupo e forma por tipo: nenhuma distinção depende só da cor. */
export const TYPES: Record<string, { label: string; group: string; token: string; symbol: string }> = {
  Disaster: { label: "Desastre", group: "Evento", token: "--series-2", symbol: "diamond" },
  WeatherAlert: { label: "Alerta", group: "Evento", token: "--series-2", symbol: "triangle" },
  WeatherObservation: { label: "Clima estimado", group: "Evento", token: "--series-2", symbol: "circle" },
  Damage: { label: "Dano declarado", group: "Impacto", token: "--series-3", symbol: "rect" },
  EconomicLoss: { label: "Prejuízo declarado", group: "Impacto", token: "--series-3", symbol: "roundRect" },
  Territory: { label: "Território", group: "Lugar e exposição", token: "--series-1", symbol: "diamond" },
  EconomicActivity: { label: "Atividade econômica", group: "Lugar e exposição", token: "--series-1", symbol: "rect" },
  Crop: { label: "Cultura agrícola", group: "Lugar e exposição", token: "--series-1", symbol: "circle" },
  DataSource: { label: "Fonte de dados", group: "Fonte", token: "--text-muted", symbol: "pin" },
};
export const RELATIONS: Record<string, string> = {
  OCCURRED_IN: "registrado em",
  HAS_DAMAGE: "dano declarado",
  HAS_LOSS: "prejuízo declarado",
  ALERTS_FOR: "alerta para",
  EXPOSED_TO: "atividade presente em",
  PRODUCES: "produz",
  CONTAINS: "contém",
  BORDERS: "faz divisa com",
  SUPPORTED_BY: "informado por",
  OBSERVED_IN: "estimado para",
};

export function nodeName(node: Node): string {
  const p = node.properties as Record<string, string | number | null>;
  if (node.label === "Disaster") return `${p.typology}, ${formatDate(String(p.started_on))}`;
  if (node.label === "WeatherAlert") return `${p.event}, ${p.severity}`;
  if (node.label === "WeatherObservation") return `${VARIABLES[String(p.variable)]}, ${formatDate(String(p.local_date))}: ${p.value == null ? "sem dado" : `${formatNumber(Number(p.value))} ${p.unit}`}`;
  const name = String(p.name ?? p.item ?? p.sector ?? node.id);
  return name === "unspecified" ? "Não especificado" : name;
}

interface Props {
  nodes: Node[];
  edges: Edge[];
  selected: string | null;
  onSelect: (id: string) => void;
}

export function GraphView({ nodes, edges, selected, onSelect }: Props) {
  const option = useMemo(() => {
    const visible = new Set(nodes.map((n) => n.id));
    return {
      animation: false,
      tooltip: { renderMode: "richText", formatter: (p: { dataType: string; name: string; data: { title?: string } }) => p.data.title ?? "" },
      series: [{
        type: "graph",
        layout: "force",
        roam: "move",
        draggable: true,
        force: { repulsion: 420, edgeLength: 110, layoutAnimation: false },
        edgeSymbol: ["none", "arrow"],
        edgeSymbolSize: 7,
        lineStyle: { color: token("--border-strong"), width: 1.5 },
        label: { show: nodes.length <= 40, position: "right", color: token("--text"), overflow: "truncate", width: 130, formatter: (p: { data: { short: string } }) => p.data.short },
        labelLayout: { hideOverlap: true },
        data: nodes.map((node) => {
          const type = TYPES[node.label]!;
          return {
            id: node.id,
            name: node.id,
            short: nodeName(node),
            title: `${type.label}: ${nodeName(node)}`,
            symbol: type.symbol,
            symbolSize: node.id === selected ? 30 : 18,
            itemStyle: { color: token(type.token), borderColor: token(node.id === selected ? "--text" : "--surface"), borderWidth: 2 },
          };
        }),
        links: edges
          .filter((e) => visible.has(e.from) && visible.has(e.to))
          .map((e) => ({ source: e.from, target: e.to, title: RELATIONS[e.type] ?? e.type })),
      }],
    };
  }, [nodes, edges, selected]);
  return (
    <Chart
      option={option}
      height={520}
      label="Desenho das relações. A lista ao lado traz os mesmos registros e pode ser usada pelo teclado."
      onClick={({ dataType, data }) => {
        if (dataType === "node") onSelect((data as { id: string }).id);
      }}
    />
  );
}
