"use client";

import { useEffect, useRef } from "react";
import { X } from "lucide-react";
import { SiteContactForm } from "@/components/site/contact-form";
import { CONTACT } from "@/lib/contact-mail";
import { contact, hero, menu } from "@/lib/site-content";
import { tribarPhoto } from "@/lib/site-media";

/** What marks a link as a way to the form: a press on one opens the form's sheet. */
export const WORK_LINK = "[data-an-work]";

/** The form's sheet (ADR-0228 amendment 9, after the reference the lead gave on 2026-12-22): the page's one button, in
 * the header, the menu and the page's last section, opens it over the page, which is dimmed and out of focus behind it.
 * Two cards: a black one with the logo's triangle and what to tell us, and a white one with the form
 * (components/site/contact-form.tsx), which writes an email and sends nothing.
 *
 * It is the browser's own dialog, so the focus is kept inside it, Escape closes it and the focus goes back to the button
 * that opened it. A press on the dimmed page closes it too, and while it is open the page behind does not scroll. Any link marked `data-an-work` opens it: this listens for
 * presses on the whole page, so the links stay plain links, and where this is not on the page, or its script has not
 * come, they lead where they say: the contact section, or an email. A press that asks for a new tab is left alone. */
export function WorkDialog() {
  const sheet = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const dialog = sheet.current;
    if (!dialog || typeof dialog.showModal !== "function") return;
    // The page behind does not scroll while the sheet is open: a wheel or a finger over the dimmed page moves nothing, and
    // over the cards it moves the cards alone, where they are taller than the window. The page is listened to as a whole,
    // and only while the sheet is open: the dimmed page around the cards is not part of the dialog's own box.
    const box = dialog.querySelector<HTMLElement>(".an-work-box");
    const hold = (event: Event) => {
      const inside = box !== null && event.target instanceof Node && box.contains(event.target);
      if (!inside || box.scrollHeight <= box.clientHeight) event.preventDefault();
    };
    const free = () => {
      document.removeEventListener("wheel", hold);
      document.removeEventListener("touchmove", hold);
    };
    const onClick = (event: MouseEvent) => {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      if (!(event.target instanceof Element) || !event.target.closest(WORK_LINK)) return;
      event.preventDefault();
      if (dialog.open) return;
      dialog.showModal();
      document.addEventListener("wheel", hold, { passive: false });
      document.addEventListener("touchmove", hold, { passive: false });
    };
    document.addEventListener("click", onClick);
    dialog.addEventListener("close", free);
    return () => {
      document.removeEventListener("click", onClick);
      dialog.removeEventListener("close", free);
      free();
    };
  }, []);

  return (
    <dialog
      ref={sheet}
      className="an-work"
      aria-labelledby="an-work-title"
      onClick={(event) => {
        // the dimmed page around the cards is the dialog itself
        if (event.target === event.currentTarget) event.currentTarget.close();
      }}
    >
      <div className="an-work-box">
        <div className="an-work-lead">
          {/* Not marked to load late: it is the first window's own picture, fetched already, and a late picture inside a
              closed dialog is not loaded at all until the sheet opens (WebKit in the checks, 2026-12-22). */}
          <img className="an-work-object" src={tribarPhoto.src} width={tribarPhoto.width} height={tribarPhoto.height} alt="" decoding="async" />
          <h2 className="an-work-title" id="an-work-title">
            {hero.primary.label}
          </h2>
          <p>{contact.lede}</p>
          <p className="an-work-mail">
            <span>{contact.direct}</span>
            <a href={`mailto:${CONTACT.email}`}>{CONTACT.email}</a>
          </p>
        </div>
        <div className="an-work-sheet">
          <button type="button" className="an-work-close" aria-label={menu.close} onClick={() => sheet.current?.close()}>
            <X size={18} aria-hidden="true" />
          </button>
          <SiteContactForm to={CONTACT.email} />
        </div>
      </div>
    </dialog>
  );
}
