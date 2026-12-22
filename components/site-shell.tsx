"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState, type CSSProperties, type MouseEvent, type ReactNode, type RefObject } from "react";
import { ArrowLeft, ArrowRight, ArrowUp, ArrowUpRight } from "lucide-react";
import { headerLinksToProjects, isAppPath, isCanvasPath, isPublicPath, primaryNav, sectionHref, shownSocialLinks, isBarePath } from "@/lib/site-nav";
import { AT_TOP, headerAfterFocus, headerAfterLock, headerAfterScroll, type HeaderMemory, type HeaderPage, overDarkGround } from "@/components/header-scroll";
import { company, footer, hero, menu as menuWords } from "@/lib/site-content";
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
 * leads to the home page at that place. `work` marks it as a way to the form, which a press opens over the home page
 * (components/site/work-dialog.tsx). */
function SectionLink({ href, onHome, onClick, className, style, work, children }: { href: string; onHome: boolean; onClick?: () => void; className?: string; style?: CSSProperties; work?: boolean; children: ReactNode }) {
  const mark = work ? { "data-an-work": "" } : {};
  if (onHome)
    return (
      <a className={className} style={style} href={href.slice(1)} onClick={onClick} {...mark}>
        {children}
      </a>
    );
  return (
    <Link className={className} style={style} href={href} onClick={onClick} {...mark}>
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

/** The public page's dark grounds (app/site.css): each section that is a picture or stands on the pictures' black says so
 * itself, and the page's foot is one. */
const DARK_GROUNDS = '[data-an-ground="dark"], .an-footer';
/** The event the page's stage sends when the first window stops or starts being a dark ground (components/site/stage.tsx
 * has the same word). */
const GROUND_EVENT = "an:ground";

/** The header's ink on the public page (ADR-0228 amendments 4 and 9; the lead's review of 2026-12-14): the header has no
 * ground there and stays at the window's top while the page moves under it, so over a dark ground its logo and controls
 * take the light ink. This reads, at every scroll, whether the line across the header's middle is inside one of the dark
 * grounds, and writes `data-ground="dark"` on the header when it is; app/site.css draws it. One ground is not black all
 * the way: the industries go back to paper over the ramp at their foot. And on the held stage the first window stays in
 * place while its picture draws in from under the header: the stage says when (it takes the mark off the section, and
 * sends the event). */
function useHeaderGround(header: RefObject<HTMLElement | null>, active: boolean) {
  useEffect(() => {
    const element = header.current;
    if (!active || !element) return;
    let frame = 0;
    const read = () => {
      frame = 0;
      const grounds = Array.from(document.querySelectorAll<HTMLElement>(DARK_GROUNDS), (ground) => {
        const at = ground.getBoundingClientRect();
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
    window.addEventListener(GROUND_EVENT, onScroll);
    return () => {
      cancelAnimationFrame(frame);
      window.removeEventListener("scroll", onScroll);
      window.removeEventListener("resize", onScroll);
      window.removeEventListener(GROUND_EVENT, onScroll);
      delete element.dataset.ground;
    };
  }, [header, active]);
}

/** The header (ADR-0228 amendments 1 and 9): the logo at the left, and at the right the menu's button and the way to an
 * engineer, the one thing the page asks of a visitor. The site is one page, so the menu lists its places; on any other
 * page the same items lead back to it. The team's way in to the internal software is not here but at the foot of the page
 * (the footer).
 *
 * The menu is a sheet at the window's right, over the page, which is dimmed and out of focus behind it (app/site.css). Its
 * button comes before it; opening moves the focus to the first place, Escape closes it and returns to the button, and a
 * press on the dimmed page, the focus leaving the header and the sheet, or a change of page closes it. While it is open
 * the page behind does not scroll under the pointer. The workspace keeps its own header: the logo and the ways back. */
export function SiteHeader() {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const header = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const menu = useRef<HTMLDivElement>(null);
  const close = () => setOpen(false);
  const app = isAppPath(pathname);
  const onHome = isPublicPath(pathname);

  // The workspace's header is another one, and stays where it is. On a page kept from before the header is a bar that
  // leaves on the way down and comes back on the way up; on the public page only its logo does, and the controls stay.
  useHeaderScroll(header, !app);
  useHeaderGround(header, onHome);
  useEffect(() => {
    setOpen(false);
  }, [pathname]);
  useEffect(() => {
    if (!open) return;
    const sheet = menu.current;
    sheet?.querySelector<HTMLElement>("a")?.focus({ preventScroll: true });
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      event.preventDefault();
      setOpen(false);
      toggle.current?.focus();
    }
    // The focus leaving the header and the sheet, as Tab past the sheet's last link does, closes it.
    function onFocus(event: Event) {
      const target = event.target as Node;
      if (!header.current?.contains(target) && !sheet?.contains(target)) setOpen(false);
    }
    // The page behind stays where it is: a wheel or a finger over the dimmed page moves nothing.
    // The page behind does not scroll while the menu is open: a wheel or a finger over the dimmed page or the header moves
    // nothing, and over the sheet it moves the sheet alone, where the sheet is taller than the window.
    const places = sheet?.querySelector<HTMLElement>(".an-menu-sheet");
    const still = [sheet?.querySelector<HTMLElement>(".an-menu-shade"), header.current];
    const stay = (event: Event) => event.preventDefault();
    const within = (event: Event) => {
      if (places && places.scrollHeight <= places.clientHeight) event.preventDefault();
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("focusin", onFocus);
    for (const move of ["wheel", "touchmove"] as const) {
      for (const part of still) part?.addEventListener(move, stay, { passive: false });
      places?.addEventListener(move, within, { passive: false });
    }
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("focusin", onFocus);
      for (const move of ["wheel", "touchmove"] as const) {
        for (const part of still) part?.removeEventListener(move, stay);
        places?.removeEventListener(move, within);
      }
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
  // On the public page the header lies over the page and has no ground; on a page kept from before it is a bar from the
  // start (`is-plain`).
  const places = primaryNav.filter((item) => item.href !== CONTACT_HREF);
  const talk = { label: hero.primary.label, href: CONTACT_HREF };
  const elsewhere = shownSocialLinks();
  return (
    <>
      <header ref={header} className={onHome ? "an-header" : "an-header is-plain"} data-menu={open ? "open" : undefined}>
        <Wordmark onClick={close} />
        <button ref={toggle} type="button" className="an-menu-toggle" aria-label={open ? "Close menu" : "Open menu"} aria-expanded={open} aria-controls={MENU_ID} onClick={() => setOpen(!open)}>
          <span>{open ? menuWords.close : menuWords.open}</span>
          <i className="an-menu-bars" aria-hidden="true" />
        </button>
        <SectionLink href={talk.href} onHome={onHome} onClick={close} className="an-cta" work>
          {talk.label}
        </SectionLink>
      </header>
      <div id={MENU_ID} ref={menu} className="an-menu" data-open={open ? "" : undefined}>
        <div className="an-menu-shade" aria-hidden="true" onClick={close} />
        <nav className="an-menu-sheet" aria-label="Main navigation">
          <ul className="an-menu-places">
            {places.map((item, index) => (
              <li key={item.href}>
                <SectionLink href={item.href} onHome={onHome} onClick={close} style={{ "--i": index } as CSSProperties}>
                  <span>{item.label}</span>
                </SectionLink>
              </li>
            ))}
          </ul>
          <div className="an-menu-foot">
            <SectionLink href={talk.href} onHome={onHome} onClick={close} className="an-button" work>
              {talk.label} <ArrowRight size={17} aria-hidden="true" />
            </SectionLink>
            {elsewhere.map((link) => (
              <a key={link.label} href={link.href} target="_blank" rel="noopener noreferrer" aria-label={`Anisotropy on ${link.label} (opens in a new tab)`}>
                {link.label} <ArrowUpRight size={14} aria-hidden="true" />
              </a>
            ))}
          </div>
        </nav>
      </div>
    </>
  );
}

/** Back to top: the page scrolls to the top and the focus goes with it, to the logo, so the next Tab continues from the header.
 * Without a script the link still goes to the page's content. */
function backToTop(event: MouseEvent<HTMLAnchorElement>) {
  event.preventDefault();
  window.scrollTo({ top: 0 });
  document.querySelector<HTMLElement>(".an-header .wordmark")?.focus({ preventScroll: true });
}

/** The light under the pointer on the footer's name (ADR-0228 amendment 9): while a pointer is over the page's foot the
 * name is lit where the pointer is, in the colours of the scale (app/site.css). This says where the pointer is, measured
 * from the name and from the mark beside it, which is a picture of its own. Only where there is a pointer that hovers. */
function useNameLight(name: RefObject<HTMLAnchorElement | null>, active: boolean) {
  useEffect(() => {
    const element = name.current;
    const foot = element?.closest<HTMLElement>("footer");
    if (!active || !element || !foot || !window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
    const mark = element.querySelector<HTMLElement>(".an-footer-mark");
    let frame = 0, x = 0, y = 0;
    const draw = () => {
      frame = 0;
      const around = element.getBoundingClientRect();
      element.style.setProperty("--mx", `${(x - around.left).toFixed(1)}px`);
      element.style.setProperty("--my", `${(y - around.top).toFixed(1)}px`);
      if (mark) {
        const at = mark.getBoundingClientRect();
        element.style.setProperty("--mx-mark", `${(x - at.left).toFixed(1)}px`);
        element.style.setProperty("--my-mark", `${(y - at.top).toFixed(1)}px`);
      }
      element.dataset.lit = "";
    };
    const onMove = (event: PointerEvent) => {
      if (event.pointerType !== "mouse") return;
      x = event.clientX;
      y = event.clientY;
      if (!frame) frame = requestAnimationFrame(draw);
    };
    const onLeave = () => {
      cancelAnimationFrame(frame);
      frame = 0;
      delete element.dataset.lit;
    };
    foot.addEventListener("pointermove", onMove, { passive: true });
    foot.addEventListener("pointerleave", onLeave);
    return () => {
      cancelAnimationFrame(frame);
      foot.removeEventListener("pointermove", onMove);
      foot.removeEventListener("pointerleave", onLeave);
      delete element.dataset.lit;
    };
  }, [name, active]);
}

/** The footer (ADR-0228 amendments 1 and 9): the page's dark foot. First what the company is, the page's sections, the
 * company's pages elsewhere (lib/site-nav.ts, each in a new tab, so each with the north-east arrow) and the address to
 * write to; then the name, large, across the whole width, lit under the pointer; and a last quiet row with the year, the
 * note on the pictures, the team's way in to the internal software and the way back to the top. "Team login" is here and
 * nowhere else on the page: an address behind the sign-in, which passes a signed-in browser on to the workspace
 * (app/login). It is a plain link, so the browser loads it and the sign-in can ask. Absent in the workspace, which is an
 * app. */
export function SiteFooter() {
  const pathname = usePathname();
  const name = useRef<HTMLAnchorElement>(null);
  const shown = !isAppPath(pathname) && !isBarePath(pathname);
  useNameLight(name, shown);
  if (!shown) return null;
  const elsewhere = shownSocialLinks();
  const onHome = isPublicPath(pathname);
  return (
    <footer className="an-footer">
      <div className="an-footer-grid">
        <div className="an-footer-brand">
          <p>{company.descriptor}</p>
        </div>
        <div>
          <span className="an-footer-label">Site</span>
          <ul>
            {primaryNav.map((item) => (
              <li key={item.href}>
                <SectionLink href={item.href} onHome={onHome}>
                  {item.label}
                </SectionLink>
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
      <Link ref={name} className="an-footer-name" href="/" aria-label="Anisotropy home" onClick={onHome ? toPageTop : undefined}>
        <i className="an-footer-mark" aria-hidden="true" />
        <span>Anisotropy</span>
      </Link>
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
