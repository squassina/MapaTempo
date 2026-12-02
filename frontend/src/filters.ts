import { useCallback, useState } from "react";

export interface Filters {
  ibge_code: string | null;
  start: string;
  end: string;
  phenomenon: string | null;
}

const DATE = /^\d{4}-\d{2}-\d{2}$/;

/** Sem filtros na URL, mostra o último ano civil completo. */
export function parseFilters(search: string, today = new Date()): Filters {
  const query = new URLSearchParams(search);
  const year = today.getFullYear() - 1;
  const code = query.get("ibge_code");
  let start = query.get("start") ?? "";
  let end = query.get("end") ?? "";
  if (!DATE.test(start) || !DATE.test(end) || start > end) [start, end] = [`${year}-01-01`, `${year}-12-31`];
  return { ibge_code: code && /^35\d{5}$/.test(code) ? code : null, start, end, phenomenon: query.get("phenomenon") || null };
}

export function filtersToSearch(filters: Filters): string {
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) if (value) query.set(key, value);
  return `?${query}`;
}

/** Os filtros vivem na URL: o endereço copiado reproduz a tela. */
export function useFilters(): [Filters, (change: Partial<Filters>) => void] {
  const [filters, setFilters] = useState(() => parseFilters(window.location.search));
  const update = useCallback((change: Partial<Filters>) => {
    setFilters((previous) => {
      const next = { ...previous, ...change };
      window.history.replaceState(null, "", filtersToSearch(next));
      return next;
    });
  }, []);
  return [filters, update];
}
