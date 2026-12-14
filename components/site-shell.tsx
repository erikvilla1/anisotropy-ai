"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type MouseEvent, type ReactNode, type RefObject } from "react";
import { ArrowLeft, ArrowRight, ArrowUp, ArrowUpRight, Menu, X } from "lucide-react";
import { headerLinksToProjects, isAppPath, isCanvasPath, isPublicPath, primaryNav, sectionHref, shownSocialLinks, isBarePath } from "@/lib/site-nav";
import { AT_TOP, headerAfterFocus, headerAfterLock, headerAfterScroll, type HeaderMemory, type HeaderPage, overDarkGround } from "@/components/header-scroll";
import { company, footer, hero } from "@/lib/site-content";
import { beatAt, frameAt, HELD } from "@/lib/site-graphics";
import { CONTACT } from "@/lib/contact-mail";
import "@/app/site.css";

/** The logo (ADR-0080): the triangle, then the name, both drawn by `app/brand.css` from the vector files in
 * `public/assets/brand/`. The word itself stays in the link, hidden from view, for screen readers and search engines. */
function Wordmark({ onClick }: { onClick?: () => void }) {
  const onHome = isPublicPath(usePathname());
  return (
    <Link
      className="wordmark"
      href="/"
      aria-label="Anisotropy home"
      onClick={(event) => {
        onClick?.();
        if (onHome) toPageTop(event);
      }}
    >
      <span className="brand-mark" aria-hidden="true" />
      <span className="brand-name">Anisotropy</span>
    </Link>
  );
}

/** On the home page the logo is the way to its top: the page goes there itself, and the address gives up the place it
 * named. The router is not asked, because it does not move for "/" on the page that is "/", and while the hosted site
 * still answers "/" with the way back to /early-access (ADR-0228) it takes the two for one page and stays where it is. A
 * press that asks for a new tab or window is left to the browser. */
function toPageTop(event: MouseEvent<HTMLAnchorElement>) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  window.scrollTo({ top: 0 });
  if (window.location.hash) window.history.replaceState(null, "", window.location.pathname + window.location.search);
}

/** A link to one of the home page's sections, which lib/site-nav.ts gives as "/#place". On the home page, at either of its
 * addresses, it is a plain link to the place: the browser goes there itself, on a second press too, and asks the server
 * for nothing. The router's link does neither: it does not move for an address that has not changed, and behind the
 * hosted site's old redirect rule it changes the address and leaves the page where it was. On any other page the link
 * leads to the home page at that place. */
function SectionLink({ item, onHome, onClick, className, children }: { item: { label: string; href: string }; onHome: boolean; onClick?: () => void; className?: string; children?: ReactNode }) {
  if (onHome)
    return (
      <a className={className} href={item.href.slice(1)} onClick={onClick}>
        {item.label}
        {children}
      </a>
    );
  return (
    <Link className={className} href={item.href} onClick={onClick}>
      {item.label}
      {children}
    </Link>
  );
}

/** The contact section's address, which the header's button leads to. */
const CONTACT_HREF = sectionHref("contact");

const MENU_ID = "site-menu";

/** The site header on scroll: it leaves as the page goes down and comes back, as a bar fixed to the window's top, as soon as
 * the page goes up (the rule is components/header-scroll.ts; app/site.css draws it). This reads the page at every scroll,
 * whenever the focus comes into the header and whenever a stage locks the page, and writes the answer on the header as
 * `data-scroll`: nothing at the page's top, "away" or "hidden" while it is out of sight above the window, "shown" while it
 * is the bar. It is written straight on the element, not through React's state, so the header changes in the frame the
 * page scrolled in. At the page's top the header has no ground of its own and lies over the page (ADR-0228). */
function useHeaderScroll(header: RefObject<HTMLElement | null>, active: boolean) {
  useEffect(() => {
    const element = header.current;
    if (!active || !element) return;
    const root = document.documentElement;
    let memory: HeaderMemory = AT_TOP;
    // The page as the rule sees it. Each part is read only when the rule asks for it, and on most scrolls it asks for little.
    const page: HeaderPage = {
      // Past its foot a phone's page springs back up, and that is not a scroll up: the page counts as at its foot.
      get y() {
        return Math.min(window.scrollY, root.scrollHeight - root.clientHeight);
      },
      get height() {
        return element.offsetHeight;
      },
      // The folded navigation's button and the Services panel's each say when they are open. One that is not drawn does
      // not count: the folded navigation's stays as it was when the window grows wide.
      get expanded() {
        return [...element.querySelectorAll('[aria-expanded="true"]')].some((control) => control.getClientRects().length > 0);
      },
      get focused() {
        return element.querySelector(":focus-visible") !== null;
      },
      // A stage that takes the scroll over (components/home/tour-driver.ts) locks the page while a step plays on it and
      // for a moment after the page was stopped there. No page mounts one now: the home page's demo follows the scroll.
      get scripted() {
        return root.hasAttribute("data-tour-lock");
      },
    };
    const write = (next: HeaderMemory) => {
      const before = memory.state;
      memory = next;
      if (next.state === before) return;
      if (next.state === "top") {
        delete element.dataset.scroll;
        return;
      }
      // Straight from the page's flow to the bar: it is first put above the window, and the browser is made to take note,
      // so that it slides in from there.
      if (before === "top" && next.state === "shown") {
        element.dataset.scroll = "away";
        void element.offsetHeight;
      }
      element.dataset.scroll = next.state;
    };
    const onScroll = () => write(headerAfterScroll(memory, page));
    const onFocus = () => write(headerAfterFocus(memory, page));
    // That lock goes on without a scroll, and on a stage that holds the window a gesture plays a step and scrolls nothing.
    const lock = new MutationObserver(() => {
      if (root.hasAttribute("data-tour-lock")) write(headerAfterLock(memory, page));
    });
    onScroll(); // a page that opens already scrolled, as a reload does
    window.addEventListener("scroll", onScroll, { passive: true });
    element.addEventListener("focusin", onFocus);
    lock.observe(root, { attributes: true, attributeFilter: ["data-tour-lock"] });
    return () => {
      window.removeEventListener("scroll", onScroll);
      element.removeEventListener("focusin", onFocus);
      lock.disconnect();
      delete element.dataset.scroll;
    };
  }, [header, active]);
}

/** The public page's black grounds (app/site.css): the fiber band, the sections on the pictures' black, the repair and the
 * page's foot. */
const DARK_GROUNDS = ".an-band, .an-night, .an-repair, .an-footer";

/** The bar's ground on the public page (ADR-0228 amendment 4; the lead's review of 2026-12-14): where the bar comes back
 * over one of the page's black grounds it is black, with its logo, links and button in the light ink. This reads, at
 * every scroll, whether the line across the bar's middle is inside one of those grounds, and writes `data-ground="dark"`
 * on the header when it is; app/site.css draws it. Two of the grounds are not black all the way: the problem comes out
 * of the page's grey over the ramp at its head, and the industries go back to paper over the ramp at their foot. And on
 * the held stage (amendment 7) the problem lies over the whole window from the page's top, clear while the hero stands:
 * it is a black ground from the stage's second frame, which is read from the scroll as the stage reads it. */
function useHeaderGround(header: RefObject<HTMLElement | null>, active: boolean) {
  useEffect(() => {
    const element = header.current;
    if (!active || !element) return;
    // the stage is held where the window allows it and motion is wanted (components/site/hero.tsx, app/site.css)
    const held = window.matchMedia(`${HELD} and (prefers-reduced-motion: no-preference)`);
    let frame = 0;
    const read = () => {
      frame = 0;
      const grounds = Array.from(document.querySelectorAll<HTMLElement>(DARK_GROUNDS), (ground) => {
        const at = ground.getBoundingClientRect();
        if (ground.matches(".an-problem")) {
          const stage = ground.closest<HTMLElement>(".an-stage");
          if (stage && held.matches) {
            const around = stage.getBoundingClientRect();
            const span = around.height - window.innerHeight;
            const through = span > 0 ? Math.min(1, Math.max(0, -around.top / span)) : 0;
            return frameAt(beatAt(through)) > 0 ? { top: around.top, bottom: around.bottom } : { top: Infinity, bottom: -Infinity };
          }
          return { top: at.top + (Number.parseFloat(getComputedStyle(ground).getPropertyValue("--ramp")) || 0) * 0.55, bottom: at.bottom };
        }
        const ramp = ground.matches(".an-industries-section") ? Number.parseFloat(getComputedStyle(ground, "::after").height) || 0 : 0;
        return { top: at.top, bottom: at.bottom - ramp * 0.55 };
      });
      if (overDarkGround(element.offsetHeight / 2, grounds)) element.dataset.ground = "dark";
      else delete element.dataset.ground;
    };
    const onScroll = () => {
      if (!frame) frame = requestAnimationFrame(read);
    };
    read();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      delete element.dataset.ground;
    };
  }, [header, active]);
}

/** The header (ADR-0228 amendment 1): the logo, the page's sections and the way to an engineer. The site is one page, so
 * each item is a place on it; on any other page the same items lead back to it. The button at the right is the contact
 * section, the one thing the page asks of a visitor; the team's way in to the internal software is not here but at the
 * foot of the page (the footer). On narrow screens the items fold into a menu: its button comes before it, so the next Tab
 * after opening reaches the links; opening moves the focus to the first link, Escape closes it and returns to the button,
 * and a press outside the header, the focus leaving it or a change of page closes it. The workspace keeps its own header:
 * the logo and the ways back. */
export function SiteHeader() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const header = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLElement>(null);
  const close = () => setOpen(false);
  const app = isAppPath(pathname);

  // The workspace's header is another one, and stays where it is.
  useHeaderScroll(header, !app);
  useHeaderGround(header, isPublicPath(pathname));
  useEffect(() => {
    setOpen(false);
  }, [pathname]);
  useEffect(() => {
    if (!open) return;
    menu.current?.querySelector<HTMLElement>("a")?.focus();
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setOpen(false);
      toggle.current?.focus();
    }
    // A press outside the header, or Tab past the menu's last link into the page, closes it.
    function onOutside(event: Event) {
      if (!header.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onOutside);
    document.addEventListener("focusin", onOutside);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onOutside);
      document.removeEventListener("focusin", onOutside);
    };
  }, [open]);

  // the pages in layout D draw none: the model takes the window, under the canvas shell's floating logo (ADR-0134 amendment 1)
  if (isCanvasPath(pathname)) return null;
  // the team's sign-in stands alone (ADR-0145)
  if (isBarePath(pathname)) return null;
  if (app)
    return (
      <header className="site-header chat-site-header">
        <Wordmark />
        <div className="chat-site-links">
          {headerLinksToProjects(pathname) ? (
            <Link className="text-button is-projects" href="/workspace">
              <ArrowLeft size={15} /> All projects
            </Link>
          ) : null}
          <Link className="text-button is-website" href="/">
            <ArrowLeft size={15} /> Back to website
          </Link>
        </div>
      </header>
    );
  // On the public page the header lies over the page's top and has no ground until it comes back as the bar; on a page kept
  // from before it is a bar from the start (`is-plain`).
  const onHome = isPublicPath(pathname);
  const places = primaryNav.filter((item) => item.href !== CONTACT_HREF);
  const talk = (
    <SectionLink item={{ label: hero.primary.label, href: CONTACT_HREF }} onHome={onHome} onClick={close} className="an-cta">
      <ArrowRight size={15} aria-hidden="true" />
    </SectionLink>
  );
  return (
    <header ref={header} className={onHome ? "an-header" : "an-header is-plain"}>
      <Wordmark onClick={close} />
      <nav id={MENU_ID} ref={menu} className={`an-nav ${open ? "open" : ""}`} aria-label="Main navigation">
        {places.map((item) => (
          <SectionLink item={item} key={item.href} onHome={onHome} onClick={close} />
        ))}
        {talk}
      </nav>
      {talk}
      <button
        ref={toggle}
        type="button"
        className="an-menu-toggle"
        aria-label={open ? "Close menu" : "Open menu"}
        aria-expanded={open}
        aria-controls={MENU_ID}
        onClick={() => setOpen(!open)}
      >
        {open ? <X size={20} /> : <Menu size={20} />}
      </button>
    </header>
  );
}

/** Back to top: the page scrolls to the top and the focus goes with it, to the logo, so the next Tab continues from the header.
 * Without a script the link still goes to the page's content. */
function backToTop(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault();
  window.scrollTo({ top: 0 });
  document.querySelector<HTMLElement>(".an-header .wordmark")?.focus({ preventScroll: true });
}

/** The footer (ADR-0228 amendment 1): the page's dark foot. The name, large, across the whole width; under it what the
 * company is and where, the page's sections, the company's pages elsewhere (lib/site-nav.ts, each in a new tab, so each
 * with the north-east arrow) and the address to write to; and a last quiet row with the year, the note on the pictures,
 * the team's way in to the internal software and the way back to the top. "Team login" is here and nowhere else on the
 * page: an address behind the sign-in, which passes a signed-in browser on to the workspace (app/login). It is a plain
 * link, so the browser loads it and the sign-in can ask. Absent in the workspace, which is an app. */
export function SiteFooter() {
  const pathname = usePathname();
  if (isAppPath(pathname) || isBarePath(pathname)) return null;
  const elsewhere = shownSocialLinks();
  const onHome = isPublicPath(pathname);
  return (
    <footer className="an-footer">
      <Link className="an-footer-name" href="/" aria-label="Anisotropy home" onClick={onHome ? toPageTop : undefined}>
        <i className="an-footer-mark" aria-hidden="true" />
        <span>Anisotropy</span>
      </Link>
      <div className="an-footer-grid">
        <div className="an-footer-brand">
          <p>{company.descriptor}</p>
        </div>
        <div>
          <span className="an-footer-label">Site</span>
          <ul>
            {primaryNav.map((item) => (
              <li key={item.href}>
                <SectionLink item={item} onHome={onHome} />
              </li>
            ))}
          </ul>
        </div>
        <div>
          <span className="an-footer-label">Elsewhere</span>
          <ul aria-label="Anisotropy elsewhere">
            {elsewhere.map((link) => (
              <li key={link.label}>
                <a href={link.href} target="_blank" rel="noopener noreferrer" aria-label={`Anisotropy on ${link.label} (opens in a new tab)`}>
                  {link.label} <ArrowUpRight size={14} aria-hidden="true" />
                </a>
              </li>
            ))}
          </ul>
        </div>
        <div>
          <span className="an-footer-label">Write to us</span>
          <ul>
            <li>
              <a href={`mailto:${CONTACT.email}`}>{CONTACT.email}</a>
            </li>
          </ul>
        </div>
      </div>
      <div className="an-footer-row">
        <span>© {new Date().getFullYear()} Anisotropy</span>
        <span className="an-footer-note">{footer.note}</span>
        <a className="an-team-login" href={footer.teamLogin.href}>
          {footer.teamLogin.label}
        </a>
        <a href="#main" onClick={backToTop}>
          Back to top <ArrowUp size={13} aria-hidden="true" />
        </a>
      </div>
    </footer>
  );
}
