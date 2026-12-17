/**
 * Minimal bottom status footer for the ThirdEye cybersecurity portal.
 */
export default function LoginFooter() {
  const currentYear = new Date().getFullYear();

  return (
    <footer className="relative z-10 w-full border-t border-[rgba(110,150,180,0.12)] bg-[#050608]/90">
      <div className="mx-auto flex max-w-5xl flex-col items-center justify-between gap-1.5 px-4 py-2.5 text-[11px] text-[#8293A5] sm:flex-row sm:px-6">
        <span>
          &copy; {currentYear}{" "}
          <span className="font-medium text-[#D8E2EA]">ThirdEye</span> —
          AI-Assisted Forensic Investigation &amp; Evidence Intelligence
        </span>
        <span className="font-mono-tech text-[10px] text-[#00C8E8]/85">
          SYS.BUILD // DEMO v0.1
        </span>
      </div>
    </footer>
  );
}
