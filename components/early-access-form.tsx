"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight } from "lucide-react";

/** Where the page sends the address: the Worker's one public path (worker/early-access.ts, JOIN_PATH). */
const JOIN_PATH = "/early-access/join";
const NOT_SENT = "We could not take your email just now. Try again in a minute.";

type State = { kind: "idle" } | { kind: "sending" } | { kind: "done"; detail: string } | { kind: "failed"; detail: string };

/** The early-access form (ADR-0145): one field and one button. The address goes to the Worker, which hands it to the list;
 * the page says what the Worker answers. `company` is a field no person sees: a program that fills it is dropped there. */
export function EarlyAccessForm() {
  const [email, setEmail] = useState("");
  const [trap, setTrap] = useState("");
  const [state, setState] = useState<State>({ kind: "idle" });

  async function send(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (state.kind === "sending") return;
    setState({ kind: "sending" });
    try {
      const answer = await fetch(JOIN_PATH, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ email, company: trap }) });
      const body: unknown = await answer.json().catch(() => null);
      const said = typeof body === "object" && body !== null ? Reflect.get(body, "detail") : null;
      const detail = typeof said === "string" && said !== "" ? said : NOT_SENT;
      setState(answer.ok ? { kind: "done", detail } : { kind: "failed", detail });
    } catch {
      setState({ kind: "failed", detail: NOT_SENT });
    }
  }

  if (state.kind === "done")
    return (
      <p className="early-done" role="status">
        {state.detail}
      </p>
    );
  return (
    <form className="early-form" onSubmit={send} noValidate>
      <label className="early-label" htmlFor="early-email">
        Enter your email to get early access when it opens.
      </label>
      <div className="early-row">
        <input id="early-email" name="email" type="email" inputMode="email" autoComplete="email" required maxLength={254} placeholder="you@company.com"
          value={email} onChange={(event) => setEmail(event.target.value)} aria-describedby="early-note early-error" aria-invalid={state.kind === "failed" || undefined} />
        <button type="submit" className="early-send" disabled={state.kind === "sending"}>
          {state.kind === "sending" ? "Sending" : "Request early access"} <ArrowRight size={16} aria-hidden="true" />
        </button>
      </div>
      {/* Not for people: hidden from sight, from the keyboard and from assistive technology. */}
      <div className="early-trap" aria-hidden="true">
        <label htmlFor="early-company">Company</label>
        <input id="early-company" name="company" type="text" tabIndex={-1} autoComplete="off" value={trap} onChange={(event) => setTrap(event.target.value)} />
      </div>
      <p className="early-error" id="early-error" role="alert">
        {state.kind === "failed" ? state.detail : ""}
      </p>
      <p className="early-note" id="early-note">
        We will only email you about access to Anisotropy.
      </p>
    </form>
  );
}
