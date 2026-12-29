import type { Client, ClientInput, ConnEvent, HostIface, Run, Summary, SystemInfo } from "./types";

const BASE = import.meta.env.VITE_API_BASE ?? "/api";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

function describe(detail: unknown): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    // FastAPI validation errors
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => {
        const field = d.loc?.filter((x) => x !== "body").join(".");
        return `${field ? field + ": " : ""}${(d.msg ?? "").replace(/^Value error, /, "")}`;
      })
      .join("; ");
  }
  return "Unexpected response from the server";
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(BASE + path, {
      ...init,
      headers: { "Content-Type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "Can't reach the VPNDOCTOR backend. Start it from the backend folder: python -m uvicorn app.main:app --port 8000");
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    if (!body && res.status >= 500) {
      // Vite's dev proxy answers with an empty 5xx when the backend isn't listening.
      throw new ApiError(res.status, "The VPNDOCTOR backend isn't responding on port 8000.\nStart it from the backend folder: python -m uvicorn app.main:app --port 8000");
    }
    throw new ApiError(res.status, describe(body?.detail) || `Request failed (${res.status})`);
  }
  return body as T;
}

export const api = {
  system: () => request<SystemInfo>("/system"),
  summary: () => request<Summary>("/summary"),
  clients: () => request<Client[]>("/clients"),
  createClient: (data: ClientInput) => request<Client>("/clients", { method: "POST", body: JSON.stringify(data) }),
  updateClient: (id: string, data: Partial<ClientInput>) =>
    request<Client>(`/clients/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteClient: (id: string) => request<void>(`/clients/${id}`, { method: "DELETE" }),
  checkClient: (id: string) => request<Run>(`/clients/${id}/check`, { method: "POST" }),
  checkAll: () => request<{ checked: number }>("/checks/run", { method: "POST" }),
  latestRun: (id: string) => request<Run>(`/clients/${id}/runs/latest`),
  connect: (id: string) => request<Client>(`/clients/${id}/connect`, { method: "POST" }),
  disconnect: (id: string) => request<Client>(`/clients/${id}/disconnect`, { method: "POST" }),
  interfaces: () => request<HostIface[]>("/interfaces"),
  discover: () => request<{ added: number }>("/discover", { method: "POST" }),
  streamUrl: `${BASE}/stream`,
  events: (clientId?: string, limit = 60) =>
    request<ConnEvent[]>(`/events?limit=${limit}${clientId ? `&client_id=${clientId}` : ""}`),
};
