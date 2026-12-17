/**
 * Centralized RBAC permission mapping and UI authorization helpers.
 *
 * Uses backend permission codes from app/core/rbac_catalog.py as the
 * single source of truth. Frontend checks control UI visibility only;
 * backend API authorization remains authoritative.
 */

export const MODULE_PERMISSIONS = Object.freeze({
  dashboard: null,
  cases: "cases:view",
  evidence: "evidence:view",
  "image-analysis": "analysis:image",
  "video-intelligence": "analysis:video",
  fingerprints: "biometrics:fingerprint",
  "dna-records": "biometrics:dna",
  correlation: "correlation:view",
  "investigation-management": "tasks:view",
  "case-insights": "insights:view",
  reports: "reports:view",
  settings: null,
});

export function getModulePermission(moduleId) {
  return Object.prototype.hasOwnProperty.call(MODULE_PERMISSIONS, moduleId)
    ? MODULE_PERMISSIONS[moduleId]
    : null;
}

export function isRestrictedReviewerAccount(user) {
  return user?.account_status === "Restricted Reviewer";
}

export function canPerformWriteAction(user, hasPermission, permission) {
  if (!user || isRestrictedReviewerAccount(user)) {
    return false;
  }
  if (!permission) {
    return true;
  }
  return typeof hasPermission === "function" ? hasPermission(permission) : false;
}
