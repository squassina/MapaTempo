import type { FeatureCollection } from "geojson";
import { type GeoJSONSource, Map as MapLibre, NavigationControl, Popup, ScaleControl, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import type { Coverage } from "../api/client";
import { t } from "../i18n";
import { coverageGap, formatInstant, SOURCES } from "../labels";

export interface MapData {
  features: { properties: { ibge_code: string; name: string; disaster_count: number | null } }[];
  coverage: Coverage;
}

interface Props {
  data: MapData;
  selected: string | null;
  start: string;
  end: string;
  onSelect: (code: string) => void;
}

// Sem isto, o worker é procurado em um endereço que o Vite não publica, e o mapa fica em branco.
setWorkerUrl(workerUrl);

const CLASSES = [
  { from: 0, label: "0", token: "--map-0" },
  { from: 1, label: t("1 a 2"), token: "--map-1" },
  { from: 3, label: t("3 a 5"), token: "--map-2" },
  { from: 6, label: t("6 ou mais"), token: "--map-3" },
];
const BOUNDS: [[number, number], [number, number]] = [[-53.2, -25.4], [-44.1, -19.7]];
const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || "#888888";

export function countText(count: number | null): string {
  if (count === null) return t("Sem cobertura da fonte");
  return count === 1 ? t("1 desastre registrado") : t("{0} desastres registrados", count);
}

/** Só as malhas da própria API: nenhum mapa de fundo externo recebe o que o usuário consulta. */
export function TerritoryMap({ data, selected, start, end, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<MapLibre | null>(null);
  const select = useRef(onSelect);
  select.current = onSelect;
  const [ready, setReady] = useState(false);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let instance: MapLibre;
    try {
      instance = new MapLibre({
        container: container.current!,
        style: { version: 8, sources: {}, layers: [{ id: "back", type: "background", paint: { "background-color": token("--surface") } }] },
        bounds: BOUNDS,
        fitBoundsOptions: { padding: 12 },
        attributionControl: false,
        cooperativeGestures: true,
        locale: {
          "Map.Title": t("Mapa"),
          "NavigationControl.ZoomIn": t("Aproximar"),
          "NavigationControl.ZoomOut": t("Afastar"),
          "CooperativeGesturesHandler.WindowsHelpText": t("Use Ctrl + rolagem para ampliar o mapa"),
          "CooperativeGesturesHandler.MacHelpText": t("Use ⌘ + rolagem para ampliar o mapa"),
          "CooperativeGesturesHandler.MobileHelpText": t("Use dois dedos para mover o mapa"),
        },
      });
    } catch {
      setFailed(true);
      return;
    }
    map.current = instance;
    instance.addControl(new NavigationControl({ showCompass: false }));
    instance.addControl(new ScaleControl({ unit: "metric" }));
    const popup = new Popup({ closeButton: false, closeOnClick: false });
    instance.on("load", () => {
      instance.addSource("municipalities", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
      instance.addLayer({
        id: "fill",
        type: "fill",
        source: "municipalities",
        paint: {
          "fill-color": [
            "case",
            ["==", ["typeof", ["get", "disaster_count"]], "number"],
            ["step", ["to-number", ["get", "disaster_count"], 0], token("--map-0"), ...CLASSES.slice(1).flatMap((c) => [c.from, token(c.token)])],
            token("--map-none"),
          ] as never,
        },
      });
      instance.addLayer({ id: "line", type: "line", source: "municipalities", paint: { "line-color": token("--surface"), "line-width": 0.6 } });
      instance.addLayer({
        id: "selected",
        type: "line",
        source: "municipalities",
        filter: ["==", ["get", "ibge_code"], ""],
        paint: { "line-color": token("--text"), "line-width": 2.5 },
      });
      instance.on("click", "fill", (event) => {
        const code = event.features?.[0]?.properties?.ibge_code;
        if (code) select.current(code);
      });
      instance.on("mousemove", "fill", (event) => {
        const properties = event.features?.[0]?.properties;
        if (!properties) return;
        instance.getCanvas().style.cursor = "pointer";
        const content = document.createElement("div");
        const name = document.createElement("strong");
        name.textContent = properties.name;
        content.append(name, document.createElement("br"), countText(properties.disaster_count ?? null));
        popup.setLngLat(event.lngLat).setDOMContent(content).addTo(instance);
      });
      instance.on("mouseleave", "fill", () => {
        instance.getCanvas().style.cursor = "";
        popup.remove();
      });
      setReady(true);
    });
    return () => {
      map.current = null;
      instance.remove();
    };
  }, []);

  useEffect(() => {
    if (ready) map.current?.getSource<GeoJSONSource>("municipalities")?.setData(data as unknown as FeatureCollection);
  }, [ready, data]);
  useEffect(() => {
    if (ready) map.current?.setFilter("selected", ["==", ["get", "ibge_code"], selected ?? ""]);
  }, [ready, selected]);

  const gap = coverageGap(data.coverage, start, end);
  return (
    <figure className="map">
      {failed ? (
        <p className="state">{t("Este navegador não conseguiu desenhar o mapa. Use a busca de município e a tabela de desastres.")}</p>
      ) : (
        <div ref={container} className="map-canvas" role="img" aria-label={t("Mapa de desastres registrados por município. Para escolher pelo teclado, use o filtro Município.")} />
      )}
      <figcaption>
        <ul className="legend" aria-label={t("Desastres registrados no período")}>
          {CLASSES.map((c) => <li key={c.from}><span style={{ background: `var(${c.token})` }} /> {c.label}</li>)}
          <li><span style={{ background: "var(--map-none)" }} /> {t("Sem cobertura")}</li>
        </ul>
        {gap && <p className="notice">{gap}</p>}
        <small>
          {t("Desastres por município, sem precisão de endereço. Fontes: {0} (coletado em {1}) e malha do IBGE.", SOURCES.atlas, formatInstant(data.coverage.last_success_at))}
        </small>
      </figcaption>
    </figure>
  );
}
