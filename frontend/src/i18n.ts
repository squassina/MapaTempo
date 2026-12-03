import { messages } from "./messages";

export const LANGUAGES = { pt: "Português", en: "English", es: "Español" };
const LOCALES = { pt: "pt-BR", en: "en-GB", es: "es" };
export type Language = keyof typeof LANGUAGES;

const saved = document.cookie.match(/(?:^|; )lang=(\w+)/)?.[1];
/** Escolha salva ou, sem ela, a primeira língua do navegador que existe aqui. Fixa até a página recarregar. */
export const language = ([saved, ...navigator.languages].map((l) => l?.slice(0, 2)).find((l) => l && Object.hasOwn(LOCALES, l)) ?? "pt") as Language;
export const locale = LOCALES[language];
document.documentElement.lang = locale;

export function setLanguage(next: string) {
  document.cookie = `lang=${next}; path=/; max-age=31536000; SameSite=Lax`;
  window.location.reload();
}

type Key = keyof typeof messages;

function find(key: string): string | undefined {
  if (language === "pt") return key;
  return Object.hasOwn(messages, key) ? messages[key as Key][language === "en" ? 0 : 1] : undefined;
}

const fill = (text: string, values: unknown[]) => text.replace(/\{(\d+)\}/g, (_, i) => String(values[i]));

/** Texto da interface. A chave é o próprio texto em português. */
export const t = (key: Key, ...values: unknown[]): string => fill(find(key)!, values);

/** Texto vindo da API, com ou sem números. O que não tem tradução aparece como veio. */
export function tr(text: string): string {
  const exact = find(text);
  if (exact !== undefined) return exact;
  const numbers: string[] = [];
  const found = find(text.replace(/\d+/g, (n) => `{${numbers.push(n) - 1}}`));
  return found === undefined ? text : fill(found, numbers);
}
