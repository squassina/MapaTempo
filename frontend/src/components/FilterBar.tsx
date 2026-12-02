import { useEffect, useState } from "react";
import { useApi } from "../api/client";
import type { Filters } from "../filters";

interface Props {
  filters: Filters;
  municipalities: { ibge_code: string; name: string }[];
  onChange: (change: Partial<Filters>) => void;
}

export function FilterBar({ filters, municipalities, onChange }: Props) {
  const phenomena = useApi("/phenomena");
  const selected = municipalities.find((m) => m.ibge_code === filters.ibge_code)?.name ?? "";
  const [name, setName] = useState(selected);
  const [dates, setDates] = useState({ start: filters.start, end: filters.end });
  useEffect(() => setName(selected), [selected]);

  function pickMunicipality(text: string) {
    setName(text);
    const found = municipalities.find((m) => m.name.toLowerCase() === text.trim().toLowerCase());
    if (found) onChange({ ibge_code: found.ibge_code });
    else if (!text.trim()) onChange({ ibge_code: null });
  }

  function pickDate(change: Partial<typeof dates>) {
    const next = { ...dates, ...change };
    setDates(next);
    if (next.start && next.end && next.start <= next.end && next.start >= "1900") onChange(next);
  }

  const invalid = Boolean(dates.start && dates.end && dates.start > dates.end);
  return (
    <form className="filters" onSubmit={(event) => event.preventDefault()}>
      <label>
        Início
        <input type="date" value={dates.start} onChange={(event) => pickDate({ start: event.target.value })} />
      </label>
      <label>
        Fim
        <input type="date" value={dates.end} aria-invalid={invalid} onChange={(event) => pickDate({ end: event.target.value })} />
      </label>
      <label>
        Município
        <input
          type="search"
          list="municipalities"
          placeholder="Todo o estado"
          value={name}
          onChange={(event) => pickMunicipality(event.target.value)}
        />
      </label>
      <datalist id="municipalities">
        {municipalities.map((m) => <option key={m.ibge_code} value={m.name} />)}
      </datalist>
      <label>
        Fenômeno
        <select value={filters.phenomenon ?? ""} onChange={(event) => onChange({ phenomenon: event.target.value || null })}>
          <option value="">Todos</option>
          {(phenomena.data ?? []).map((item) => <option key={item}>{item}</option>)}
        </select>
      </label>
      {invalid && <p className="state-error" role="alert">O início deve ser anterior ao fim.</p>}
    </form>
  );
}
