# ADR-0228: The public site is one page that sells composites engineering, the early-access list is gone, and the software is the team's own behind "Team login"

- Status: Proposed
- Date: 2026-12-12
- Decided by: not yet decided by the founder. Asked for by Kai Saucedo, 2026-12-11 ("cancel the email sign up and early access list. we're not doing that anymore. so just land on anisotropy.dev"; "we're simply gonna be a consulting composites company"; "the software will be internal and proprietary"; "rename it to like team login"; "We dont need the resources anymore either so we can hide it"; "everyones been mocking it for how similar it looks to anduril and physicsx") | Drafted by: Claude Code
- Related: [ADR-0145](ADR-0145-a-public-early-access-page-that-collects-emails-in-front-of-the-invite-only-site-with-access-still-guarding-everything-else.md), [ADR-0077](ADR-0077-the-home-hero-follows-physicsx-the-material-photo-full-bleed-a-twelve-column-grid-the-3d-stack-in-a-lens-and-the-header-over-it.md), [ADR-0058](ADR-0058-one-name-anisotropy-five-service-pages-under-a-services-menu-the-calculator-on-the-home-page-and-a-contact-page.md), `lib/site-content.ts`, `lib/site-media.ts`, `lib/site-nav.ts`, `app/site.css`, `components/site/`, `components/site-shell.tsx`, `app/page.tsx`, `app/early-access/page.tsx`, `worker/index.ts`, `wrangler.jsonc`, `docs/walkthroughs/public-site.md`
- Area: website, hosting

## Context

The company changed what it sells. Until now the site sold software: a laminate calculator, coupon finite element analysis and a workspace, with an early-access page that collected emails in front of an invite-only site (ADR-0145). As of 2026-12-11 the company sells engineering work on composite structures (step-patch repair, wing and structural repair, nondestructive evaluation; the list is not final), and the software is the team's own tool.

The site therefore had three problems. It asked visitors to join a list for a product that is no longer offered. Its pages (five service pages for software services, an industries page, an about page, the Resources libraries, a product demo on the home page) described the wrong business. And its look followed PhysicsX on purpose (ADR-0077) and was close to Anduril's, which people outside the team had noticed.

The team has no licensed photography or film. Kai made a set of generated studio renders and loops for the site on 2026-12-12 (Nano Banana Pro through Higgsfield, in a separate thread of the project).

The hosted site is behind Cloudflare Access, and a redirect rule sends a visitor without a session to `/early-access` (docs/walkthroughs/early-access.md). Only `/early-access`, `/_next`, `/assets/brand` and `/favicon.ico` are let through. Changing that needs the Cloudflare dashboard, which the pull request cannot do.

## Options considered

1. Keep the pages and restyle them. Rejected: the words would still sell software, and each page past the first needs its own way through Access.
2. A new site of several pages (about, one page per service, industries, contact). Rejected for now: the services are not final, so the pages would be thin; a client reads one page; and every page added is one more path to open in Cloudflare.
3. One page of eight sections, with everything a client needs to decide whether to write to us. Chosen.

For the look:

1. A full-bleed film behind the headline. Rejected: it is the pattern the site is being compared to, and there is no film.
2. Drawings only, made by code. Considered and built first: an engineering drawing on black is the company's own subject and nobody else's look. On its own it lacks the weight of a real object.
3. Drawings as the language of the page, with a few generated renders shown as specimens (an aircraft, a satellite, a rocket's fins, carbon fiber), each beside the drawing that explains it. Chosen.

For the rollout:

1. Show the new page only after Cloudflare is changed. Rejected: the code and the dashboard would have to change in the same hour, and until then visitors would get the old list form.
2. Make `/early-access` the same page. Chosen: the rule that is already on then shows the new site from the first deploy, and nothing in Cloudflare has to change for a visitor to see it.

For the old pages: `/about`, `/services` and its five pages and `/industries` were never public (Access stood in front of them), so they are deleted and not redirected. `/contact` is kept as a pass to `/#contact` because the team has used it in messages.

## Decision

- The public site is one page, `/`, in eight sections: the statement, the problem, services, a step-patch repair from start to finish, industries, approach, team, contact. Every word of it is in `lib/site-content.ts`, so a service or an industry is added by editing one file.
- The page is drawn as an engineering sheet on black, in the logo's green and blue, with Inter for words and Geist Mono for labels. The eight sections are the eight plies of a symmetric layup, [0/+45/90/−45]s, shown in a rail at the left. Each visual is a numbered figure.
- The early-access list is removed: the form, the Worker's `/early-access/join` and the page's own look. `/early-access` renders the home page.
- The software is not offered. The header's "Workspace" is "Team login", which leads to `/login` and from there to the workspace. The Resources pages (`/library`, `/sources`, `/calculator`, `/data`) stay where they are for the team and are linked from nowhere on the public page.
- The contact form writes an email in the visitor's own email app, as before (ADR-0058); nothing is sent from the page.
- No number, client name or claim of performance appears on the page (docs/brain/voice.md).

## As built (2026-12-12)

- `components/site/home.tsx` is the page. `components/site/hero.tsx` and `micrograph.ts` draw Fig. 01, a laminate in section, in WebGL: it is inspected, analyzed, repaired and proved in a loop, and follows the pointer. `components/site/repair-sequence.tsx` and `figures/step-patch-sequence.tsx` draw one stepped repair in section, played by the scroll. `figures/service-figures.tsx` draws the plan of a stepped repair, a wing box and an ultrasonic scan. `components/site/industries.tsx` shows each industry twice: a render, and our drawing of its composite parts (`figures/industry-figures.tsx`).
- The renders and their loops are generated pictures, not photographs of real hardware. They show no real aircraft, spacecraft or customer part, and the footer says so. The stills are in `public/assets/site/`, converted to WebP, and the loops beside them as MP4 (the largest 2.0 MB). A loop is fetched and played only while it is in the window, and a visitor who asks for reduced motion keeps the still (`components/site/loop-video.tsx`).
- Every picture and loop is imported, so the build serves it from `/_next/static/media`, which Access already lets through (`lib/site-media.ts`).
- `components/site/pass-to-home.tsx`: on `/early-access` the page asks for `/` without following redirects. If `/` answers, the browser goes there. If not, the visitor stays and only the address shown becomes `/`, so they read `anisotropy.dev`.
- Header and footer: `components/site-shell.tsx`, drawn by `app/site.css`. The pages kept from before get the same header on a solid ground. The workspace's own header is unchanged.
- Removed: `app/about`, `app/services`, `app/industries`, the early-access styles and form, `worker/early-access.ts` and its route, `/early-access/join` in `wrangler.jsonc`.
- Differences from the plan: the home page's old parts (`components/home/`, `components/services/`, `lib/services.ts`, `lib/about-content.ts` and their styles) are no longer mounted but are not deleted in this change, to keep it reviewable. The `RESEND_API_KEY` secret is no longer read and has to be deleted by hand. Making `/` itself public is a Cloudflare change and is not done (docs/walkthroughs/public-site.md).
- The page veil (ADR-0070, `components/page-transition.tsx`) changes in two places, found by the browser suite. The public page under its other address is one page, so setting the address shown to `/` brings no veil. And the lift of any page that comes in by a link is held at black until that page's first picture (`data-held`): the router measures the page in the update that brings it in, and WebKit had the lift 0.23 s to 0.29 s on before the public page was first drawn.
- A page loaded at a place (`/#team`) is brought there and held there while it settles, until the visitor moves it (`components/site/arrive-at-place.tsx`). The hero's WebGL picture is set up after the page's first picture, and the reveal rule is armed before the page is first measured (`components/site/motion.tsx`).

## Why (evidence)

- `npm test`: 1134 tests, 1133 pass, 1 skipped (2026-12-12). `npm run typecheck`: clean.
- `NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000 npm run build`: exit 0; the export holds `index.html`, `early-access.html` and the four loops under `_next/static/media`.
- `BROWSER_CHANNEL=chromium npm run test:site`: see the pull request for the run on the final build. `tests/browser/site.spec.ts` plays the redirect rule in front of the page and checks that `/early-access` is the whole site, that every picture and loop comes from a path the rule leaves alone, and that no request but the page's one question is sent back.
- That the page reads as the company's own and not as another's is a judgment, and there is no measure of it yet. Kai reviews it on the scroll-through recording and on the site.
- That the Cloudflare steps in the walkthrough do what they say is UNVERIFIED: they were written from Cloudflare's documentation of application paths, not run.

## Consequences

- A visitor without a session sees the new site at once, at `/early-access` with `anisotropy.dev` in the address bar. The site is still not indexed by search engines until `/` is opened.
- The services, industries and every sentence are one file to edit. A second page (a case study, a careers page) is new work, and a new path to open in Cloudflare.
- The page depends on WebGL for Fig. 01 and falls back to the ply labels on black without it.
- Code for the old home page and service pages is dead until it is deleted. The Resources pages are reachable by address for a signed-in member only.
- docs/brain/company.md still describes the software company and needs the founder's edit.

## How we will know it was wrong

- A prospective client says they could not tell what the company does or how to reach it after reading the page.
- The comparison to Anduril or PhysicsX is made again about the new page.
- The page's largest picture takes more than 2.5 s to show on a phone connection (Largest Contentful Paint), measured on the hosted site once it is public.
- The team needs a second public page within a month, which would say one page was too little.
