import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import {
  AlertCircle,
  ArrowRight,
  Check,
  Eye,
  EyeOff,
  Info,
  Lock,
  Mail,
  ShieldCheck,
} from "lucide-react";
import BrandLogo from "./BrandLogo";
import { useAuth } from "../context/AuthContext";
import { validateLoginFields } from "../services/authService";

/**
 * Centered ThirdEye investigator login card using the reusable dark
 * cybersecurity design system tokens and FastAPI JWT authentication.
 */
export default function LoginForm() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [rememberMe, setRememberMe] = useState(false);
  const [showPassword, setShowPassword] = useState(false);

  const [errors, setErrors] = useState({});
  const [authError, setAuthError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [touched, setTouched] = useState({ email: false, password: false });
  const [forgotNoticeOpen, setForgotNoticeOpen] = useState(false);

  const { login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const handleEmailChange = (e) => {
    const nextEmail = e.target.value;
    setEmail(nextEmail);
    if (authError) setAuthError("");

    if (touched.email) {
      const nextErrors = validateLoginFields({ email: nextEmail, password });
      setErrors((prev) => ({ ...prev, email: nextErrors.email }));
    }
  };

  const handlePasswordChange = (e) => {
    const nextPassword = e.target.value;
    setPassword(nextPassword);
    if (authError) setAuthError("");

    if (touched.password) {
      const nextErrors = validateLoginFields({ email, password: nextPassword });
      setErrors((prev) => ({ ...prev, password: nextErrors.password }));
    }
  };

  const handleBlur = (field) => {
    setTouched((prev) => ({ ...prev, [field]: true }));
    const nextErrors = validateLoginFields({ email, password });
    setErrors((prev) => ({ ...prev, [field]: nextErrors[field] }));
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (submitting) return;

    setTouched({ email: true, password: true });
    setForgotNoticeOpen(false);
    setAuthError("");

    const fieldErrors = validateLoginFields({ email, password });
    setErrors(fieldErrors);
    if (Object.keys(fieldErrors).length > 0) {
      return;
    }

    setSubmitting(true);
    try {
      const result = await login({ email, password, rememberMe });
      setErrors(result.errors || {});

      if (!result.ok) {
        setAuthError(
          result.errorMessage || "Authentication failed. Please try again."
        );
        return;
      }

      const targetPath = location.state?.from?.pathname || "/dashboard";
      navigate(targetPath, { replace: true });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <section
      aria-label="ThirdEye Investigator Sign In"
      className="te-card relative w-full max-w-[460px] px-6 py-5 sm:px-8 sm:py-6"
    >
      {/* Subtle cyan top hairline */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-12 top-0 h-px bg-gradient-to-r from-transparent via-[#00C8E8]/55 to-transparent"
      />

      {/* 1-3. Large Animated Forensic Eye Logo, Title & Subtitle */}
      <div className="pb-4 border-b border-[rgba(110,150,180,0.14)]">
        <BrandLogo />
      </div>

      {/* 4-6. Access Label, Heading & Short Description */}
      <div className="mt-4 mb-4 space-y-1.5 text-center">
        <div className="te-status-badge px-2.5 py-1 mx-auto">
          <ShieldCheck className="h-3.5 w-3.5 text-[#00C8E8]" />
          <span className="font-mono-tech text-[10px] font-medium uppercase tracking-wider text-[#00C8E8]">
            SECURE INVESTIGATION ACCESS
          </span>
        </div>

        <h2 className="text-xl font-semibold tracking-tight text-[#D8E2EA] pt-1">
          Sign in to ThirdEye
        </h2>
        <p className="text-xs sm:text-[13px] text-[#8293A5] leading-relaxed">
          Authenticate with authorized investigator credentials to access case
          evidence and forensic analysis workspaces.
        </p>
      </div>

      {/* 7-12. Login Form & Demo Status */}
      <form onSubmit={handleSubmit} noValidate className="space-y-4">
        {/* Official Email */}
        <div className="space-y-1.5">
          <label
            htmlFor="login-email"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Official Email
          </label>
          <div className="relative">
            <Mail
              aria-hidden="true"
              className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 transition-colors ${
                errors.email ? "text-red-400" : "text-[#8293A5]"
              }`}
            />
            <input
              id="login-email"
              name="email"
              type="email"
              autoComplete="email"
              placeholder="officer@agency.gov.in"
              value={email}
              onChange={handleEmailChange}
              onBlur={() => handleBlur("email")}
              aria-invalid={Boolean(errors.email)}
              aria-describedby={errors.email ? "login-email-error" : undefined}
              className="te-input w-full py-2.5 pl-10 pr-4 text-sm"
            />
          </div>
          {errors.email && (
            <p
              id="login-email-error"
              role="alert"
              className="flex items-center gap-1.5 text-xs text-red-400 pt-0.5"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.email}</span>
            </p>
          )}
        </div>

        {/* Password */}
        <div className="space-y-1.5">
          <label
            htmlFor="login-password"
            className="block text-xs font-medium text-[#D8E2EA]"
          >
            Password
          </label>
          <div className="relative">
            <Lock
              aria-hidden="true"
              className={`pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 transition-colors ${
                errors.password ? "text-red-400" : "text-[#8293A5]"
              }`}
            />
            <input
              id="login-password"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={handlePasswordChange}
              onBlur={() => handleBlur("password")}
              aria-invalid={Boolean(errors.password)}
              aria-describedby={
                errors.password ? "login-password-error" : undefined
              }
              className="te-input w-full py-2.5 pl-10 pr-11 text-sm"
            />
            <button
              type="button"
              onClick={() => setShowPassword((prev) => !prev)}
              aria-label={showPassword ? "Hide password" : "Show password"}
              aria-pressed={showPassword}
              className="absolute right-2 top-1/2 -translate-y-1/2 rounded p-1.5 text-[#8293A5] transition-colors hover:bg-[#101D2B] hover:text-[#D8E2EA] focus:outline-none focus-visible:ring-2 focus-visible:ring-[#00C8E8]/50"
            >
              {showPassword ? (
                <EyeOff className="h-4 w-4" />
              ) : (
                <Eye className="h-4 w-4" />
              )}
            </button>
          </div>
          {errors.password && (
            <p
              id="login-password-error"
              role="alert"
              className="flex items-center gap-1.5 text-xs text-red-400 pt-0.5"
            >
              <AlertCircle className="h-3.5 w-3.5 shrink-0" />
              <span>{errors.password}</span>
            </p>
          )}
        </div>

        {/* Remember Me & Forgot Password */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
          <label
            htmlFor="remember-me"
            className="inline-flex items-center gap-2 cursor-pointer select-none group"
          >
            <span className="relative flex h-4 w-4 items-center justify-center">
              <input
                id="remember-me"
                type="checkbox"
                checked={rememberMe}
                onChange={(e) => setRememberMe(e.target.checked)}
                className="peer sr-only"
              />
              <span className="h-4 w-4 rounded border border-[rgba(110,150,180,0.32)] bg-[#0B1018] transition-colors peer-checked:border-[#00C8E8] peer-checked:bg-[#00C8E8] peer-focus-visible:ring-2 peer-focus-visible:ring-[#00C8E8]/40 group-hover:border-[#00C8E8]/60" />
              <Check className="pointer-events-none absolute h-3 w-3 text-[#050608] stroke-[2.75] opacity-0 transition-opacity peer-checked:opacity-100" />
            </span>
            <span className="text-xs text-[#8293A5] group-hover:text-[#D8E2EA] transition-colors">
              Remember me
            </span>
          </label>

          <button
            type="button"
            onClick={() => setForgotNoticeOpen((prev) => !prev)}
            className="text-xs font-medium text-[#00C8E8] transition-colors hover:text-[#D8E2EA] focus:outline-none focus-visible:underline"
          >
            Forgot Password?
          </button>
        </div>

        {/* UI-only Forgot Password Info Panel */}
        {forgotNoticeOpen && (
          <div
            role="status"
            className="te-surface-elevated flex items-start gap-2.5 px-3.5 py-2.5 text-xs text-[#8293A5]"
          >
            <Info className="h-4 w-4 shrink-0 text-[#00C8E8] mt-0.5" />
            <div className="space-y-0.5">
              <p className="font-medium text-[#D8E2EA]">
                Password Recovery (UI Preview)
              </p>
              <p className="leading-relaxed">
                In production, credential resets are routed through your agency
                security administrator. Self-service reset is disabled in this
                frontend preview.
              </p>
            </div>
          </div>
        )}

        {authError && (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-red-500/40 bg-red-950/35 px-3.5 py-2.5 text-xs text-red-300"
          >
            <AlertCircle className="h-4 w-4 shrink-0 text-red-400 mt-0.5" />
            <span>{authError}</span>
          </div>
        )}

        {/* Full-Width Sign In Button */}
        <button
          type="submit"
          disabled={submitting}
          className="te-btn-primary group flex w-full items-center justify-center gap-2 px-5 py-2.5 text-sm font-semibold cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
        >
          <span>{submitting ? "Signing In..." : "Sign In"}</span>
          <ArrowRight className="h-4 w-4 transition-transform duration-150 group-hover:translate-x-0.5" />
        </button>

        {/* Session Telemetry Indicator */}
        <p className="text-center font-mono-tech text-[11px] text-[#8293A5]">
          Authorized Investigator Access — JWT Session Protected.
        </p>
      </form>

      {/* 13. Small Security Notice */}
      <div className="mt-4 border-t border-[rgba(110,150,180,0.14)] pt-3.5 space-y-1 text-center">
        <p className="font-mono-tech text-[10px] uppercase tracking-wider text-[#8293A5]">
          SESSION TELEMETRY // AUTHORIZED PERSONNEL ONLY
        </p>
        <p className="text-[11px] text-[#5B6D80] leading-snug">
          AI findings are preliminary investigation support indicators requiring
          human forensic expert verification.
        </p>
      </div>
    </section>
  );
}
