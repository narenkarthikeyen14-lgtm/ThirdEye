/**
 * Authentication Service for ThirdEye.
 *
 * Integrates with FastAPI JWT endpoints:
 * - POST /api/v1/auth/login
 * - POST /api/v1/auth/refresh
 * - POST /api/v1/auth/logout
 * - GET  /api/v1/auth/me
 */

import {
  apiRequest,
  clearAuthTokens,
  getAccessToken,
  getRefreshToken,
  refreshSessionTokens,
  setAccessToken,
  setRefreshToken,
} from "./apiClient";

const EMAIL_REGEX = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

/**
 * Validates login form inputs before submitting to the backend.
 */
export function validateLoginFields({ email, password }) {
  const errors = {};
  const trimmedEmail = typeof email === "string" ? email.trim() : "";

  if (!trimmedEmail) {
    errors.email = "Please enter your official investigator email address.";
  } else if (!EMAIL_REGEX.test(trimmedEmail)) {
    errors.email =
      "Enter a valid email address (e.g., investigator@forensics.gov.in).";
  }

  if (typeof password !== "string" || password.length === 0) {
    errors.password = "Please enter your account password.";
  }

  return errors;
}

/**
 * Authenticate with email + password and store returned tokens.
 * Returns { ok, errors, user, errorMessage }.
 */
export async function login({ email, password, rememberMe = false }) {
  const errors = validateLoginFields({ email, password });
  if (Object.keys(errors).length > 0) {
    return { ok: false, errors, user: null, errorMessage: null };
  }

  try {
    const data = await apiRequest("/auth/login", {
      method: "POST",
      skipAuth: true,
      body: {
        email: email.trim(),
        password,
        remember_me: Boolean(rememberMe),
      },
    });

    setAccessToken(data.access_token);
    setRefreshToken(data.refresh_token);

    return {
      ok: true,
      errors: {},
      user: data.user,
      errorMessage: null,
    };
  } catch (err) {
    clearAuthTokens();
    return {
      ok: false,
      errors: {},
      user: null,
      errorMessage:
        err?.message || "Authentication failed. Please verify your credentials.",
    };
  }
}

/**
 * Retrieve the currently authenticated user's profile via GET /auth/me.
 */
export async function fetchCurrentUser() {
  return await apiRequest("/auth/me", { method: "GET" });
}

/**
 * Restore an authenticated session after a page reload using the session-scoped
 * refresh token and /auth/me. Returns UserProfileOut or null.
 */
export async function restoreSession() {
  const accessToken = getAccessToken();
  const refreshToken = getRefreshToken();

  if (!accessToken && !refreshToken) {
    return null;
  }

  try {
    if (!accessToken && refreshToken) {
      const refreshed = await refreshSessionTokens();
      if (refreshed?.user) {
        return refreshed.user;
      }
    }
    return await fetchCurrentUser();
  } catch {
    clearAuthTokens();
    return null;
  }
}

/**
 * Revoke the active backend session and always clear local tokens.
 */
export async function logout(allSessions = false) {
  try {
    if (getAccessToken()) {
      await apiRequest("/auth/logout", {
        method: "POST",
        body: { all_sessions: Boolean(allSessions) },
      });
    }
  } catch {
    // Clear local authentication state even if backend logout fails
  } finally {
    clearAuthTokens();
  }
}
