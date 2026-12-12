import { JOINT_HREF, PART_HREF, REPAIR_CAD_HREF, REPAIR_HREF, WING_CAD_HREF, WING_HREF, WORKSPACE_ROOT, WORKSPACES } from "./workspaces";

import { sections } from "./site-content";

/** The public site is one page (ADR-0228), and its navigation is that page's sections: Services, Industries, Approach, Team
 * and Contact, each a place on the home page. The pages the site had before (About, the five service pages, Industries,
 * Contact) are gone, and Resources, the materials library, is out of the navigation: its pages keep their addresses for
 * the team. */
export type NavItem = {
  label: string;
  href: string;
  children?: readonly { label: string; href: string }[];
};

/** The home page's address for one of its sections. */
export const sectionHref = (id: string): string => `/#${id}`;

/** Every item the navigation knows, in the page's order. The header and the footer both list them. */
export const siteNav: readonly NavItem[] = sections.filter((section) => section.nav).map((section) => ({ label: section.label, href: sectionHref(section.id) }));

/** The header's items: the same list. */
export const primaryNav: readonly NavItem[] = siteNav;

/** The public pages: the home page, and the address the hosted site sent every visitor to while it was closed, which shows
 * the same page (app/early-access/page.tsx). On them the header lies over the page's top; on every other page it is a bar. */
export const PUBLIC_PAGES: readonly string[] = ["/", "/early-access"];

export function isPublicPath(pathname: string): boolean {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return PUBLIC_PAGES.includes(path);
}

/** The old addresses that move to the workspace (ADR-0058 amendments 1 and 2), the same four as `MOVED_PAGES` in worker/routing.ts. */
export const MOVED_ADDRESSES: readonly string[] = ["/chat", "/chat/view", "/studio", "/studio/view"];

/** The workspace's own pages: the projects, one page per workspace, the wing's page of the FEA section (ADR-0118 amendment 1, in layout D
 * since ADR-0134), the wing and the repair on the CAD page (ADR-0156, ADR-0157), any part from a STEP file (ADR-0172) and the viewer a
 * solved coupon opens in. */
const APP_PAGES: readonly string[] = [WORKSPACE_ROOT, ...WORKSPACES.map((w) => w.href), WING_HREF, REPAIR_HREF, WING_CAD_HREF, REPAIR_CAD_HREF,
  PART_HREF, JOINT_HREF, `${REPAIR_HREF}/report`, `${WORKSPACE_ROOT}/fea/view`];

/** The pages in layout D (ADR-0134 amendment 1): the FEA section, the CAD section, the wing's and the repair's pages in each, and the
 * part's page (ADR-0172). They have no header: the model takes the whole window, under a floating logo that leads back to the projects.
 * The repair's report is a page for paper and keeps it. */
const CANVAS_PAGES: readonly string[] = [`${WORKSPACE_ROOT}/fea`, `${WORKSPACE_ROOT}/cad`, WING_HREF, REPAIR_HREF, WING_CAD_HREF, REPAIR_CAD_HREF, // CAD in layout D since ADR-0149
  PART_HREF, JOINT_HREF];

/** True on a page in layout D, which draws no header (ADR-0134 amendment 1). */
export function isCanvasPath(pathname: string): boolean {
  return CANVAS_PAGES.includes(pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname);
}

/** The app's addresses: the workspace's pages, and the four old addresses that move to it. They get the workspace's own header and no
 * footer. Any other path under `/workspace`, `/chat` or `/studio` is the 404 page, which keeps the site's header it was built with.
 * `/workspace/cad` is a section's page again (ADR-0124). */
/** The pages that stand alone, without the site's header and footer (ADR-0145): the address the team signs in through. The
 * early-access page was the other one until the site opened (ADR-0228). */
export const BARE_PAGES: readonly string[] = ["/login"];

export function isBarePath(pathname: string): boolean {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return BARE_PAGES.includes(path);
}

export function isAppPath(pathname: string): boolean {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return APP_PAGES.includes(path) || MOVED_ADDRESSES.includes(path);
}

/** True where the workspace's header links back to the projects: a workspace page without a toolbar of its own, the viewer. The
 * workspaces' toolbars and the wing's and the repair's cards carry "All projects" already (components/workspace/shell.tsx, canvas-shell.tsx), and
 * `/workspace` is the projects. */
export function headerLinksToProjects(pathname: string): boolean {
  const path = pathname.replace(/\/+$/, "");
  return isAppPath(path) && path.startsWith(`${WORKSPACE_ROOT}/`) && !isCanvasPath(path) && !WORKSPACES.some((w) => w.href === path);
}

/** The company's pages elsewhere, shown in the footer under the tagline (ADR-0077 amendment 60): LinkedIn and X, in that
 * order. `href` is the page's full address, as the lead gave them on 2026-11-14 (LinkedIn's is the company's page itself;
 * the address given led to its posts). An entry whose address is not filled in is not shown, so the footer never carries a
 * link that leads nowhere; `host` is where the address must lead. */
export type SocialLink = { label: string; host: string; href: string };
export const socialLinks: readonly SocialLink[] = [
  { label: "LinkedIn", host: "www.linkedin.com", href: "https://www.linkedin.com/company/anisotropy/" },
  { label: "X", host: "x.com", href: "https://x.com/anisotropy_ai" },
];
/** Whether an entry's address is a full https address on its own host. */
export const isSocialAddress = (link: SocialLink): boolean => link.href.startsWith(`https://${link.host}/`) && link.href.length > `https://${link.host}/`.length && !/\s/.test(link.href);
/** The entries the footer shows. */
export const shownSocialLinks = (links: readonly SocialLink[] = socialLinks): SocialLink[] => links.filter(isSocialAddress);

