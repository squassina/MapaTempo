import { ProvenanceProvider } from "./components/ProvenancePanel";
import { LANGUAGES, language, setLanguage, t } from "./i18n";
import { Ask } from "./pages/Ask";
import { Dashboard } from "./pages/Dashboard";
import { EventDetail } from "./pages/EventDetail";
import { GraphPage } from "./pages/Graph";
import { Sources } from "./pages/Sources";

const UUID = "[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}";

function page(path: string) {
  if (path === "/") return <Dashboard />;
  if (path === "/fontes") return <Sources />;
  if (path === "/perguntar") return <Ask />;
  const [, section, id] = path.match(new RegExp(`^/(eventos|grafo)/(${UUID})$`)) ?? [];
  if (section === "eventos") return <EventDetail id={id!} />;
  if (section === "grafo") return <GraphPage disasterId={id!} />;
  return <main><h1>{t("Página não encontrada")}</h1><p><a href="/">{t("Voltar ao painel")}</a></p></main>;
}

export function App() {
  const path = window.location.pathname;
  return (
    <ProvenanceProvider>
      <nav aria-label={t("Principal")}>
        <strong>MapaTempo</strong>
        <a href="/" aria-current={path === "/" ? "page" : undefined}>{t("Painel")}</a>
        <a href="/perguntar" aria-current={path === "/perguntar" ? "page" : undefined}>{t("Perguntar")}</a>
        <a href="/fontes" aria-current={path === "/fontes" ? "page" : undefined}>{t("Fontes")}</a>
        <select aria-label={t("Idioma")} value={language} onChange={(event) => setLanguage(event.target.value)}>
          {Object.entries(LANGUAGES).map(([code, name]) => <option key={code} value={code} lang={code}>{name}</option>)}
        </select>
      </nav>
      {page(path)}
    </ProvenanceProvider>
  );
}
