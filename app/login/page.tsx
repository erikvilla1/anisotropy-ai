import type { Metadata } from "next";
import { LoginPass } from "@/components/login-pass";

export const metadata: Metadata = {
  title: "Log in",
  description: "The Anisotropy team's sign-in.",
  robots: { index: false },
};

/** The team's way in (ADR-0145). On the hosted site this address is behind Cloudflare Access like every page but the public
 * one, so a browser that reaches it has signed in; the page only passes on to the workspace. */
export default function Login() {
  return (
    <main id="main" style={{ minHeight: "100svh", display: "grid", placeItems: "center", background: "#000000", color: "#ffffff" }}>
      <p>
        Signed in. <a href="/workspace" style={{ color: "#ffffff" }}>Open the workspace</a>
      </p>
      <LoginPass />
    </main>
  );
}
