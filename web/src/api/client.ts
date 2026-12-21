import createClient from "openapi-fetch";
import type { paths, components } from "./schema";

export type Models = components["schemas"];

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}
function csrfToken(): string | undefined {
  const cookie = document.cookie
    .split("; ")
    .find((entry) => entry.startsWith("rl_csrf="));
  return cookie?.slice("rl_csrf=".length);
}
export const api = createClient<paths>({
  baseUrl: "",
  credentials: "same-origin",
});
api.use({
  onRequest({ request }) {
    if (["POST", "PATCH", "PUT", "DELETE"].includes(request.method)) {
      const token = csrfToken();
      if (token) request.headers.set("X-RL-CSRF", token);
    }
    return request;
  },
  onResponse({ request, response }) {
    if (response.status === 401 && !request.url.endsWith("/auth/login")) {
      window.dispatchEvent(new Event("relayledger:expired"));
    }
    return response;
  },
});
export function unwrap<T>(result: {
  data?: T;
  error?: unknown;
  response: Response;
}): T {
  if (!result.response.ok) {
    const err = result.error;
    const message =
      typeof err === "object" &&
      err !== null &&
      "message" in err &&
      typeof err.message === "string"
        ? err.message
        : "Request failed (" + result.response.status + ")";
    const code =
      typeof err === "object" &&
      err !== null &&
      "code" in err &&
      typeof err.code === "string"
        ? err.code
        : "request_failed";
    throw new ApiError(result.response.status, code, message);
  }
  if (result.data === undefined)
    throw new ApiError(500, "missing_data", "Response was empty");
  return result.data;
}
export function errorMessage(error: unknown): string {
  return error instanceof ApiError
    ? error.message
    : "The local API is unavailable. Try again.";
}
