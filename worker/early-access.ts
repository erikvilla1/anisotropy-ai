/** The early-access list (ADR-0145): what the Worker decides about a visitor's email without the Cloudflare runtime, so
 * `tests/early-access.test.ts` runs it in Node. The public page (app/early-access) posts an address to JOIN_PATH; the Worker
 * checks it and hands it to Resend, where the list is kept. No address is kept by the Worker, logged, or written to the
 * repository (ADR-0042). */

/** The one path of the site that takes a visitor's email. It lies under the public page's own path, which Cloudflare Access
 * lets through without a sign-in. */
export const JOIN_PATH = "/early-access/join";

/** Where Resend takes a contact. */
export const RESEND_CONTACTS = "https://api.resend.com/contacts";

/** The longest address taken (RFC 5321) and the largest body read. */
export const EMAIL_MAX = 254;
export const BODY_MAX = 2048;

export type Join =
  | { kind: "email"; email: string }
  /** A form filled in by a program: answered as if it had been taken, and dropped. */
  | { kind: "drop" }
  | { kind: "refuse"; detail: string };

const SHAPE = /^[^\s@<>"',;]+@[^\s@<>"',;]+\.[^\s@<>"',;.]{2,}$/;

/** Reads what the page sent: `{ email, company }`. `company` is a field no person sees or fills; a program that fills every
 * field gives itself away with it. The address is trimmed and lower-cased; one that is not an address is refused in words. */
export function readJoin(body: unknown): Join {
  if (typeof body !== "object" || body === null) return { kind: "refuse", detail: "Enter your email address." };
  const email: unknown = Reflect.get(body, "email");
  const trap: unknown = Reflect.get(body, "company");
  if (typeof trap === "string" && trap.trim() !== "") return { kind: "drop" };
  if (typeof email !== "string" || email.trim() === "") return { kind: "refuse", detail: "Enter your email address." };
  const address = email.trim().toLowerCase();
  if (address.length > EMAIL_MAX || !SHAPE.test(address)) return { kind: "refuse", detail: "That does not look like an email address. Check it and try again." };
  return { kind: "email", email: address };
}

/** The request that adds the address to the list at Resend. */
export function resendRequest(email: string, apiKey: string): { url: string; init: { method: "POST"; headers: Record<string, string>; body: string } } {
  return {
    url: RESEND_CONTACTS,
    init: {
      method: "POST",
      headers: { Authorization: `Bearer ${apiKey}`, "Content-Type": "application/json" },
      body: JSON.stringify({ email, unsubscribed: false }),
    },
  };
}

export const JOINED = "Thanks. We will email you when early access opens.";
export const NOT_JOINED = "We could not take your email just now. Try again in a minute.";

/** What the visitor is told for Resend's answer. An address already on the list (409) is answered as a new one is, so the
 * page never says whether an address is on the list. */
export function joinAnswer(resendStatus: number): { status: number; detail: string } {
  if ((resendStatus >= 200 && resendStatus < 300) || resendStatus === 409) return { status: 200, detail: JOINED };
  if (resendStatus === 422) return { status: 400, detail: "That does not look like an email address. Check it and try again." };
  return { status: 503, detail: NOT_JOINED };
}
