"use client";

import { useState, type FormEvent } from "react";
import { ArrowRight } from "lucide-react";
import { MESSAGE_MAX, composeMail } from "@/lib/contact-mail";
import { contact } from "@/lib/site-content";

/** The contact form of the public site (ADR-0228), the one the contact page had (ADR-0058 amendment 6) in the site's new
 * dress. It sends nothing: the site is a static export with nothing behind it to receive a form. A press on its button
 * writes an email to `to` from what was typed (lib/contact-mail.ts) and opens the visitor's own email app with it. The line
 * under the button says so before the press, and after it gives the same email as a link. */
export function SiteContactForm({ to }: { to: string }) {
  const [written, setWritten] = useState<string | null>(null);
  function write(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const typed = new FormData(event.currentTarget);
    const field = (name: string) => String(typed.get(name) ?? "");
    const mail = composeMail(to, { name: field("name"), company: field("company"), email: field("email"), message: field("message") });
    setWritten(mail);
    window.location.href = mail;
  }
  return (
    <form className="an-form" onSubmit={write}>
      <div className="an-form-pair">
        <label className="an-field">
          <span className="an-mono">Full name</span>
          <input name="name" type="text" autoComplete="name" required maxLength={120} />
        </label>
        <label className="an-field">
          <span className="an-mono">
            Company <i>optional</i>
          </span>
          <input name="company" type="text" autoComplete="organization" maxLength={120} />
        </label>
      </div>
      <label className="an-field">
        <span className="an-mono">Email address</span>
        <input name="email" type="email" autoComplete="email" required maxLength={200} />
      </label>
      <div className="an-field">
        <label className="an-mono" htmlFor="an-message">
          Message
        </label>
        <textarea id="an-message" name="message" rows={4} required maxLength={MESSAGE_MAX} aria-describedby="an-message-help" />
        <small id="an-message-help">{contact.help}</small>
      </div>
      <button type="submit" className="an-button">
        {contact.submit} <ArrowRight size={18} aria-hidden="true" />
      </button>
      <p className="an-form-note" role="status">
        {written ? (
          <>
            Your email app should have opened with the message written. If it did not, <a href={written}>open the email here</a>, or write to {to}.
          </>
        ) : (
          "Nothing is sent from this page. Your email app opens with the message written, and you send it from there."
        )}
      </p>
    </form>
  );
}
