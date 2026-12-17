import { useId } from "react";

/**
 * Prominent digital forensic optical sensor logo for ThirdEye.
 * The outer housing, eye contour, and measurement ticks stay stationary
 * while only the concentric iris and pupil perform a smooth horizontal scan.
 */
export default function BrandLogo() {
  const uid = useId().replace(/:/g, "");
  const outerGradId = `te-eye-outer-${uid}`;
  const irisGradId = `te-eye-iris-${uid}`;
  const clipId = `te-eye-clip-${uid}`;

  return (
    <div className="flex flex-col items-center text-center select-none">
      {/* Large high-precision forensic eye SVG */}
      <div
        className="relative flex items-center justify-center"
        aria-hidden="true"
        style={{
          filter: "drop-shadow(0 0 12px rgba(0, 200, 232, 0.14))",
        }}
      >
        <svg
          viewBox="0 0 184 96"
          fill="none"
          xmlns="http://www.w3.org/2000/svg"
          className="h-[82px] w-[158px] sm:h-[90px] sm:w-[174px]"
        >
          <defs>
            <linearGradient
              id={outerGradId}
              x1="16"
              y1="20"
              x2="168"
              y2="76"
              gradientUnits="userSpaceOnUse"
            >
              <stop offset="0%" stopColor="#267BFF" />
              <stop offset="50%" stopColor="#00C8E8" />
              <stop offset="100%" stopColor="#267BFF" />
            </linearGradient>

            <radialGradient id={irisGradId} cx="50%" cy="50%" r="50%">
              <stop offset="0%" stopColor="#050608" />
              <stop offset="52%" stopColor="#0B1826" />
              <stop offset="85%" stopColor="#00C8E8" stopOpacity="0.28" />
              <stop offset="100%" stopColor="#267BFF" stopOpacity="0.12" />
            </radialGradient>

            {/* Aperture clip path matching inner eye contour */}
            <clipPath id={clipId}>
              <path d="M23 48C41.5 23.5 64.5 14 92 14C119.5 14 142.5 23.5 161 48C142.5 72.5 119.5 82 92 82C64.5 82 41.5 72.5 23 48Z" />
            </clipPath>
          </defs>

          {/* Stationary outer sensor housing brackets */}
          <path
            d="M12 36V22H26M172 36V22H158M12 60V74H26M172 60V74H158"
            stroke="rgba(110, 150, 180, 0.35)"
            strokeWidth="1.25"
            strokeLinecap="square"
          />

          {/* Horizontal lateral calibration guides */}
          <path
            d="M4 48H14M170 48H180"
            stroke="#00C8E8"
            strokeOpacity="0.55"
            strokeWidth="1.25"
          />

          {/* Vertical apex alignment ticks */}
          <path
            d="M92 4V10M92 86V92"
            stroke="#00C8E8"
            strokeOpacity="0.55"
            strokeWidth="1.25"
          />

          {/* Outer recessed shadow frame */}
          <path
            d="M17 48C38 19 63 9 92 9C121 9 146 19 167 48C146 77 121 87 92 87C63 87 38 77 17 48Z"
            fill="#070B11"
            stroke="rgba(110, 150, 180, 0.24)"
            strokeWidth="1"
          />

          {/* Fine degree ticks along upper & lower perimeter */}
          <g stroke="rgba(110, 150, 180, 0.36)" strokeWidth="1">
            <line x1="62" y1="12" x2="64" y2="16" />
            <line x1="77" y1="9" x2="78" y2="13.5" />
            <line x1="107" y1="9" x2="106" y2="13.5" />
            <line x1="122" y1="12" x2="120" y2="16" />
            <line x1="62" y1="84" x2="64" y2="80" />
            <line x1="77" y1="87" x2="78" y2="82.5" />
            <line x1="107" y1="87" x2="106" y2="82.5" />
            <line x1="122" y1="84" x2="120" y2="80" />
          </g>

          {/* Animated Iris & Pupil Assembly (ONLY this group moves) */}
          <g clipPath={`url(#${clipId})`}>
            {/* Subtle interior horizontal optical axis guide */}
            <line
              x1="24"
              y1="48"
              x2="160"
              y2="48"
              stroke="rgba(110, 150, 180, 0.14)"
              strokeWidth="0.9"
              strokeDasharray="3 4"
            />

            <g className="animate-forensic-iris">
              {/* Iris disc */}
              <circle
                cx="92"
                cy="48"
                r="22.5"
                fill={`url(#${irisGradId})`}
                stroke="#00C8E8"
                strokeWidth="1.5"
              />

              {/* Concentric measurement ring 1 (dashed) */}
              <circle
                cx="92"
                cy="48"
                r="18"
                stroke="#267BFF"
                strokeOpacity="0.8"
                strokeWidth="1.15"
                strokeDasharray="3.5 2.5"
              />

              {/* Concentric measurement ring 2 (segmented arc) */}
              <circle
                cx="92"
                cy="48"
                r="13"
                stroke="#00C8E8"
                strokeOpacity="0.72"
                strokeWidth="1.1"
                strokeDasharray="11 4 2.5 4"
              />

              {/* Radial iris sensor ticks */}
              <g stroke="#00C8E8" strokeOpacity="0.6" strokeWidth="1">
                <line x1="92" y1="25.5" x2="92" y2="29.5" />
                <line x1="92" y1="66.5" x2="92" y2="70.5" />
                <line x1="69.5" y1="48" x2="73.5" y2="48" />
                <line x1="110.5" y1="48" x2="114.5" y2="48" />
                <line x1="76.1" y1="32.1" x2="78.8" y2="34.8" />
                <line x1="107.9" y1="63.9" x2="105.2" y2="61.2" />
                <line x1="107.9" y1="32.1" x2="105.2" y2="34.8" />
                <line x1="76.1" y1="63.9" x2="78.8" y2="61.2" />
              </g>

              {/* Central dark pupil */}
              <circle
                cx="92"
                cy="48"
                r="7.4"
                fill="#050608"
                stroke="#00C8E8"
                strokeWidth="1.35"
              />

              {/* Inner optical core ring */}
              <circle
                cx="92"
                cy="48"
                r="3.2"
                stroke="#267BFF"
                strokeOpacity="0.9"
                strokeWidth="1"
              />

              {/* Precision ice-blue specular pinpoint */}
              <circle cx="94.8" cy="45.2" r="1.25" fill="#D8E2EA" />
            </g>
          </g>

          {/* Primary stationary eye outline */}
          <path
            d="M23 48C41.5 23.5 64.5 14 92 14C119.5 14 142.5 23.5 161 48C142.5 72.5 119.5 82 92 82C64.5 82 41.5 72.5 23 48Z"
            stroke={`url(#${outerGradId})`}
            strokeWidth="1.85"
            strokeLinecap="round"
            strokeLinejoin="round"
          />

          {/* Endpoint optical nodes */}
          <circle cx="23" cy="48" r="2" fill="#00C8E8" />
          <circle cx="161" cy="48" r="2" fill="#00C8E8" />
        </svg>
      </div>

      {/* Brand Title & Subtitle */}
      <h1 className="mt-2.5 text-2xl sm:text-[28px] font-semibold tracking-tight text-[#D8E2EA] leading-none">
        Third<span className="text-[#00C8E8]">Eye</span>
      </h1>
      <p className="mt-1.5 text-[11px] font-medium tracking-[0.18em] text-[#8293A5] uppercase">
        EVIDENCE INTELLIGENCE
      </p>
    </div>
  );
}
