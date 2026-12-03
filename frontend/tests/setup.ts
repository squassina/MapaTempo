import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach, vi } from "vitest";

// O jsdom se apresenta em inglês, e os testes esperam português.
document.cookie = "lang=pt";

// O jsdom não desenha WebGL nem canvas; mapa e gráficos têm equivalentes em texto, que são o que os testes verificam.
vi.mock("../src/components/Chart", () => ({ Chart: ({ label }: { label: string }) => <any>label, token: () => "#000000" }));
vi.mock("maplibre-gl", () => ({
  Map: class { constructor() { throw new Error("sem WebGL"); } },
  setWorkerUrl: () => {}, NavigationControl: class {}, Popup: class {}, ScaleControl: class {},
}));
HTMLDialogElement.prototype.showModal ??= function (this: HTMLDialogElement) { this.open = true; };
HTMLDialogElement.prototype.close ??= function (this: HTMLDialogElement) { this.open = false; this.dispatchEvent(new Event("close")); };

beforeEach(() => window.history.replaceState(null, "", "/"));
afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});
