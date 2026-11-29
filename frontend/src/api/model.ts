export type Vec3 = [number, number, number];
export type Material = "lumber" | "plywood" | "tote" | "lid";
export type PresetId = string;
export type Tote = {
  width: number; depth: number; height: number;
  body_width: number; body_depth: number; lip_width: number; lip_depth: number;
  clearance: number; lid_height: number;
};
export type Preset = Tote & { label: string; measurement_status: string };
export type Config = {
  version: 2;
  storage: "totes" | "shelves" | "mixed";
  preset: PresetId;
  tote: Tote | null;
  fit_verified: boolean;
  orientation: "short" | "long";
  quantity: number;
  width: number; height: number; depth: number;
  layout: "auto" | "manual" | "compact" | "low" | "capacity";
  rows: number; columns: number;
  gap_override: number | null;
  shelves: { bays: number; levels: number; width: number; depth: number; mixed_depth: number | null; spacing: number; side: "left" | "right" };
  bench: { enabled: boolean; height: number; depth: number; overhang: number };
  stock: {
    lengths: number[]; kerf: number; grain_locked: boolean; objective: "cost" | "waste"; owned_totes: number;
    prices: Record<"board_8" | "board_10" | "board_12" | "plywood" | "screw" | "anchor" | "tote", number>;
  };
};
export type SavedConfig = Config | (Omit<Config, "version" | "shelves"> & {
  version: 1; shelves: Omit<Config["shelves"], "mixed_depth">;
});
export type Part = {
  id: string; material: Material; description: string; dimensions: Vec3; position: Vec3; rotation: Vec3;
  assembly: string; group: string; quantity: 1; cut_length: number; cut_size: Vec3; function: string;
};
export type Manifest = {
  units: "mm"; config: Config; dimensions: Vec3; parts: Part[]; rows: number; columns: number; capacity: number;
  tote_count: number; runner_gap: number | null; bearing: number | null; warnings: string[];
};

export const initial: Config = {
  version: 2, storage: "totes", preset: "27", tote: null, fit_verified: false, orientation: "short", quantity: 12,
  width: 96, height: 82, depth: 36, layout: "auto", rows: 4, columns: 3, gap_override: null,
  shelves: { bays: 1, levels: 3, width: 24, depth: 24, mixed_depth: null, spacing: 15, side: "right" },
  bench: { enabled: false, height: 36, depth: 34, overhang: 0.75 },
  stock: {
    lengths: [8, 10, 12], kerf: 0.125, grain_locked: false, objective: "cost", owned_totes: 0,
    prices: { board_8: 4.5, board_10: 6.5, board_12: 8.5, plywood: 52, screw: 0.12, anchor: 3, tote: 12 },
  },
};

export const apiBase = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export async function request<T>(path: string, config?: SavedConfig, signal?: AbortSignal): Promise<T> {
  const response = await fetch(apiBase + path, {
    signal,
    ...(config && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(config) }),
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    const detail = data?.detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail)
      ? detail.map((item) => [item.loc?.slice(1).join(" "), item.msg].filter(Boolean).join(" — ")).join("; ")
      : `The design service returned an error (${response.status}).`);
  }
  return (response.headers.get("Content-Type")?.includes("json") ? response.json() : response.blob()) as Promise<T>;
}

export function saveFile(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function inches(mm: number, denominator = 16) {
  const n = Math.round(Math.abs(mm) * denominator / 25.4);
  const whole = Math.floor(n / denominator);
  let numerator = n % denominator;
  let bottom = denominator;
  while (numerator > 0 && numerator % 2 === 0) {
    numerator /= 2;
    bottom /= 2;
  }
  const fraction = numerator ? `${numerator}/${bottom}` : "";
  return `${mm < 0 && n > 0 ? "−" : ""}${whole || !fraction ? whole : ""}${whole && fraction ? " " : ""}${fraction}″`;
}
