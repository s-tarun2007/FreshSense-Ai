export type Batch = {
  id: string;
  name: string;
  zone: string;
  lot: string;
  crop: string;
  expiry: string | null;
  past_date: boolean;
  max_temp_c: number | null;
};
export type Reading = {
  id: string;
  device: string;
  zone: string;
  measured: string;
  temp_c: number | null;
  humidity_pct: number | null;
  gas_ohm: number | null;
  mq135_adc: number | null;
};
export type Device = { id: string; zone: string; name: string };
export type Scan = {
  comparison?: { baseline_id: string; colour_distance: number } | null;
  id: string;
  batch: string;
  name: string;
  zone: string;
  created: string;
  reasons: string[];
  review: { at: string; note: string } | null;
  sensor: Reading | null;
  vision: {
    label: string | null;
    status: string;
    model_score?: number;
    latency_ms?: number;
  };
};
export type Workspace = {
  alerts: Scan[];
  summary: { observations: number; open_alerts: number };
  batches: Batch[];
  scans: Scan[];
  devices: Device[];
  readings: Reading[];
};
export const empty: Workspace = {
  summary: { observations: 0, open_alerts: 0 },
  alerts: [],
  batches: [],
  scans: [],
  devices: [],
  readings: [],
};
export const crops = [
  "apple",
  "banana",
  "bitter gourd",
  "capsicum",
  "orange",
  "tomato",
  "other",
];
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}
export async function api<T>(
  path: string,
  method = "GET",
  body?: object,
): Promise<T> {
  const form = body instanceof FormData;
  const response = await fetch("/api" + path, {
    method,
    body: form ? body : body ? JSON.stringify(body) : undefined,
    headers: body && !form ? { "Content-Type": "application/json" } : {},
  });
  const data = await response.json();
  if (!response.ok)
    throw new ApiError(
      response.status,
      typeof data.detail === "string"
        ? data.detail
        : Array.isArray(data.detail)
          ? data.detail
              .map(
                (x: { loc: string[]; msg: string }) =>
                  x.loc.slice(1).join(" ") + " " + x.msg,
              )
              .join(". ")
          : "Request failed.",
    );
  return data;
}
export async function workspace(): Promise<Workspace> {
  const [batches, scans, devices, readings, alerts, summary] =
    await Promise.all([
      api<Batch[]>("/batches"),
      api<Scan[]>("/scans"),
      api<Device[]>("/devices"),
      api<Reading[]>("/readings"),
      api<Scan[]>("/alerts"),
      api<Workspace["summary"]>("/summary"),
    ]);
  return { batches, scans, devices, readings, alerts, summary };
}
export const when = (s: string) =>
  new Date(s).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
export const friendly = (e: unknown) =>
  e instanceof Error ? e.message : "Could not reach the server.";
export const uuid = () => crypto.randomUUID();
