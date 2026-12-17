const UUID_REGEX =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * Validate whether a string is a canonical UUID before passing it to backend API routes.
 */
export function isValidUuid(value) {
  return typeof value === "string" && UUID_REGEX.test(value.trim());
}
