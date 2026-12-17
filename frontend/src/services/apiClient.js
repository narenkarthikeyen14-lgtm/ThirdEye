/**
 * Fetch-based HTTP client for the ThirdEye FastAPI backend.
 *
 * - Reads base URL from VITE_API_BASE_URL (defaults to http://127.0.0.1:8000/api/v1).
 * - Keeps JWT access token strictly in memory.
 * - Persists opaque refresh token in sessionStorage only.
 * - Coalesces concurrent 401 responses into a single-flight refresh call.
 */

const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000/api/v1";
const REFRESH_TOKEN_STORAGE_KEY = "thirdeye_refresh_token";
const AUTH_BYPASS_REFRESH_PATHS = new Set([
  "/auth/login",
  "/auth/refresh",
  "/auth/logout",
]);

let inMemoryAccessToken = null;
let refreshInFlight = null;
let authFailureListener = null;

export class ApiError extends Error {
  constructor(message, { status = 0, isNetworkError = false, detail = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isNetworkError = isNetworkError;
    this.detail = detail;
  }
}

export function getApiBaseUrl() {
  const configured =
    typeof import.meta !== "undefined" && import.meta.env
      ? import.meta.env.VITE_API_BASE_URL
      : "";
  const base = (configured || DEFAULT_API_BASE_URL).trim();
  return base.replace(/\/+$/, "");
}

export function getAccessToken() {
  return inMemoryAccessToken;
}

export function setAccessToken(token) {
  inMemoryAccessToken = typeof token === "string" && token.trim() ? token : null;
}

export function getRefreshToken() {
  try {
    const raw = window.sessionStorage.getItem(REFRESH_TOKEN_STORAGE_KEY);
    return raw && raw.trim() ? raw : null;
  } catch {
    return null;
  }
}

export function setRefreshToken(token) {
  try {
    if (typeof token === "string" && token.trim()) {
      window.sessionStorage.setItem(REFRESH_TOKEN_STORAGE_KEY, token);
    } else {
      window.sessionStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
    }
  } catch {
    // Ignore storage errors in restricted browser contexts
  }
}

export function clearAuthTokens() {
  inMemoryAccessToken = null;
  try {
    window.sessionStorage.removeItem(REFRESH_TOKEN_STORAGE_KEY);
  } catch {
    // Ignore storage errors in restricted browser contexts
  }
}

export function setOnAuthFailure(listener) {
  authFailureListener = typeof listener === "function" ? listener : null;
}

function notifyAuthFailure() {
  clearAuthTokens();
  if (authFailureListener) {
    authFailureListener();
  }
}

function normalizePath(path) {
  return path.startsWith("/") ? path : `/${path}`;
}

async function parseResponseBody(response) {
  if (response.status === 204) {
    return null;
  }
  const contentType = response.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    try {
      return await response.json();
    } catch {
      return null;
    }
  }
  try {
    const text = await response.text();
    return text || null;
  } catch {
    return null;
  }
}

function extractErrorMessage(response, data) {
  if (data && typeof data === "object") {
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (Array.isArray(data.detail) && data.detail.length > 0) {
      const first = data.detail[0];
      if (first && typeof first.msg === "string") {
        return first.msg;
      }
    }
  }
  if (response.status === 401) {
    return "Authentication required or session expired.";
  }
  if (response.status === 403) {
    return "You do not have permission to perform this action.";
  }
  if (response.status >= 500) {
    return "The ThirdEye server encountered an error. Please try again.";
  }
  return `Request failed with status ${response.status}.`;
}

/**
 * Perform single-flight refresh token rotation via POST /auth/refresh.
 */
export async function refreshSessionTokens() {
  if (refreshInFlight) {
    return refreshInFlight;
  }

  const refreshToken = getRefreshToken();
  if (!refreshToken) {
    notifyAuthFailure();
    throw new ApiError("Session expired. Please sign in again.", { status: 401 });
  }

  refreshInFlight = (async () => {
    const url = `${getApiBaseUrl()}/auth/refresh`;
    let response;
    try {
      response = await fetch(url, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      throw new ApiError(
        "Unable to reach the ThirdEye authentication server.",
        { status: 0, isNetworkError: true }
      );
    }

    const data = await parseResponseBody(response);
    if (!response.ok || !data || !data.access_token || !data.refresh_token) {
      notifyAuthFailure();
      throw new ApiError(extractErrorMessage(response, data), {
        status: response.status,
        detail: data?.detail ?? null,
      });
    }

    setAccessToken(data.access_token);
    setRefreshToken(data.refresh_token);
    return data;
  })().finally(() => {
    refreshInFlight = null;
  });

  return refreshInFlight;
}

/**
 * Execute an HTTP request against the ThirdEye API with automatic JWT
 * attachment and single-flight 401 refresh-and-retry.
 */
export async function apiRequest(path, options = {}) {
  const normalizedPath = normalizePath(path);
  const {
    method = "GET",
    body,
    headers = {},
    skipAuth = false,
    _retried = false,
  } = options;

  const requestHeaders = { ...headers };
  if (body !== undefined && !(body instanceof FormData) && !requestHeaders["Content-Type"]) {
    requestHeaders["Content-Type"] = "application/json";
  }
  if (!skipAuth && inMemoryAccessToken) {
    requestHeaders.Authorization = `Bearer ${inMemoryAccessToken}`;
  }

  let response;
  try {
    response = await fetch(`${getApiBaseUrl()}${normalizedPath}`, {
      method,
      headers: requestHeaders,
      body:
        body === undefined
          ? undefined
          : body instanceof FormData
          ? body
          : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(
      "Unable to connect to the ThirdEye API server. Check that the backend is running.",
      { status: 0, isNetworkError: true }
    );
  }

  if (
    response.status === 401 &&
    !skipAuth &&
    !_retried &&
    !AUTH_BYPASS_REFRESH_PATHS.has(normalizedPath)
  ) {
    try {
      await refreshSessionTokens();
      return await apiRequest(normalizedPath, {
        ...options,
        _retried: true,
      });
    } catch (refreshError) {
      if (refreshError instanceof ApiError && refreshError.isNetworkError) {
        throw refreshError;
      }
      notifyAuthFailure();
      throw refreshError;
    }
  }

  const data = await parseResponseBody(response);
  if (!response.ok) {
    throw new ApiError(extractErrorMessage(response, data), {
      status: response.status,
      detail: data?.detail ?? null,
    });
  }

  return data;
}

/**
 * Execute an authenticated binary download request returning a Blob and
 * response metadata, with single-flight 401 refresh-and-retry.
 */
export async function apiDownloadBlob(path, options = {}) {
  const normalizedPath = normalizePath(path);
  const { headers = {}, _retried = false } = options;

  const requestHeaders = { ...headers };
  if (inMemoryAccessToken) {
    requestHeaders.Authorization = `Bearer ${inMemoryAccessToken}`;
  }

  let response;
  try {
    response = await fetch(`${getApiBaseUrl()}${normalizedPath}`, {
      method: "GET",
      headers: requestHeaders,
    });
  } catch {
    throw new ApiError(
      "Unable to connect to the ThirdEye API server. Check that the backend is running.",
      { status: 0, isNetworkError: true }
    );
  }

  if (
    response.status === 401 &&
    !_retried &&
    !AUTH_BYPASS_REFRESH_PATHS.has(normalizedPath)
  ) {
    try {
      await refreshSessionTokens();
      return await apiDownloadBlob(normalizedPath, {
        ...options,
        _retried: true,
      });
    } catch (refreshError) {
      if (refreshError instanceof ApiError && refreshError.isNetworkError) {
        throw refreshError;
      }
      notifyAuthFailure();
      throw refreshError;
    }
  }

  if (!response.ok) {
    const data = await parseResponseBody(response);
    throw new ApiError(extractErrorMessage(response, data), {
      status: response.status,
      detail: data?.detail ?? null,
    });
  }

  const blob = await response.blob();
  return {
    blob,
    contentDisposition: response.headers.get("content-disposition") || "",
    contentType: response.headers.get("content-type") || "",
  };
}
