const API_PREFIX = "/api/v1";

/** Resolve backend API URL using Vercel service binding on server and same-origin rewrite in browser. */
export function resolveApiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  if (typeof window === "undefined" && process.env.BACKEND_URL) {
    return new URL(`${API_PREFIX}${normalizedPath}`, process.env.BACKEND_URL).toString();
  }
  const publicBase = process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "");
  if (publicBase) {
    return `${publicBase}${normalizedPath}`;
  }
  if (typeof window !== "undefined") {
    return `${API_PREFIX}${normalizedPath}`;
  }
  return `http://127.0.0.1:8001${API_PREFIX}${normalizedPath}`;
}

export function getAuthToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("aegis_token");
}

export function setAuthToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    localStorage.setItem("aegis_token", token);
  } else {
    localStorage.removeItem("aegis_token");
  }
}

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAuthToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(options.headers as Record<string, string> | undefined),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const targetUrl = resolveApiUrl(path);
  let res: Response;
  try {
    res = await fetch(targetUrl, {
      ...options,
      headers,
      cache: "no-store",
    });
  } catch {
    throw new Error(`Unable to reach AegisQuant backend at ${targetUrl}.`);
  }

  if (!res.ok) {
    let message = `API Error (${res.status})`;
    try {
      const errBody = await res.json();
      if (errBody?.detail) {
        message = typeof errBody.detail === "string" ? errBody.detail : JSON.stringify(errBody.detail);
      }
    } catch {
      // ignore json parse failure
    }
    throw new Error(message);
  }

  return res.json() as Promise<T>;
}
