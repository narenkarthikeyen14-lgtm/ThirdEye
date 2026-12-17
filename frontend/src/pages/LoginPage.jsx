import CyberBackdrop from "../components/CyberBackdrop";
import LoginForm from "../components/LoginForm";
import LoginFooter from "../components/LoginFooter";

/**
 * Single centered cybersecurity command-interface login page.
 */
export default function LoginPage() {
  return (
    <div className="relative flex min-h-screen flex-col overflow-x-hidden bg-[#050608] text-[#D8E2EA]">
      {/* Full-screen dark cybersecurity background */}
      <CyberBackdrop />

      {/* Centered Single-Card Composition */}
      <main className="relative z-10 flex flex-1 items-center justify-center px-4 py-4 sm:px-6 sm:py-5">
        <LoginForm />
      </main>

      {/* Subtle Institutional Footer */}
      <LoginFooter />
    </div>
  );
}
