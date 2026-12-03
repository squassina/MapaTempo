import { useApi } from "../api/client";
import { AlertList } from "../components/AlertList";
import { AsyncState } from "../components/AsyncState";
import { EventTable } from "../components/EventTable";
import { ExposurePanel } from "../components/ExposurePanel";
import { FilterBar } from "../components/FilterBar";
import { MetricCard } from "../components/MetricCard";
import { type MapData, TerritoryMap } from "../components/TerritoryMap";
import { WeatherChart } from "../components/WeatherChart";
import { useFilters } from "../filters";
import { t } from "../i18n";
import { daysBetween, formatDate } from "../labels";

const MAX_SERIES_DAYS = 366;

export function Dashboard() {
  const [filters, setFilters] = useFilters();
  const { ibge_code: code, start, end, phenomenon } = filters;
  const map = useApi("/territories/map", { start, end, phenomenon });
  const summary = useApi("/dashboard/summary", { ...filters });
  const longPeriod = daysBetween(start, end) > MAX_SERIES_DAYS;
  const series = useApi("/weather/series", code && !longPeriod ? { ibge_code: code, start, end } : null);
  const municipalities = (map.data as MapData | undefined)?.features.map((f) => f.properties) ?? [];
  const place = municipalities.find((m) => m.ibge_code === code)?.name ?? (code ? code : t("Estado de São Paulo"));

  return (
    <main>
      <FilterBar filters={filters} municipalities={municipalities} onChange={setFilters} />
      <h1>{place}, {t("{0} a {1}", formatDate(start), formatDate(end))}</h1>
      <section className="split">
        <div className="card">
          <h2>{t("Desastres registrados por município")}</h2>
          <AsyncState result={map}>
            {(data) => (
              <TerritoryMap data={data as unknown as MapData} selected={code} start={start} end={end} onSelect={(ibge_code) => setFilters({ ibge_code })} />
            )}
          </AsyncState>
        </div>
        <div className="card">
          <h2>{t("Resumo do período")}</h2>
          <AsyncState result={summary}>
            {(data) => <div className="metrics">{data.metrics.map((m) => <MetricCard key={m.key} metric={m} emptyText={t("Não informado")} />)}</div>}
          </AsyncState>
        </div>
      </section>
      <section className="card">
        <h2>{t("Clima diário")}</h2>
        {!code && <p className="state">{t("Escolha um município no mapa ou no filtro para ver a série.")}</p>}
        {code && longPeriod && <p className="state">{t("A série mostra até {0} dias. Reduza o período.", MAX_SERIES_DAYS)}</p>}
        <AsyncState result={series}>{(data) => <WeatherChart series={data} />}</AsyncState>
      </section>
      <section className="card">
        <h2>{t("Desastres")}</h2>
        <EventTable filters={filters} />
      </section>
      <section className="card">
        <h2>{t("Alertas oficiais")}</h2>
        <AlertList ibgeCode={code} start={start} end={end} />
      </section>
      <section className="card">
        <h2>{t("Exposição do município")}</h2>
        {code ? <ExposurePanel ibgeCode={code} /> : <p className="state">{t("Escolha um município para ver população, economia e agricultura.")}</p>}
      </section>
    </main>
  );
}
