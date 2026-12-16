import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { sections } from "../lib/site-content";
import { BARE_PAGES, PUBLIC_PAGES, isAppPath, isBarePath, isPublicPath, isSocialAddress, primaryNav, sectionHref, shownSocialLinks, siteNav, socialLinks, type SocialLink } from "../lib/site-nav";

// The site map of ADR-0228: the public site is one page, its navigation is that page's sections, and the one way to the
// internal software is "Team login".

test("the site's navigation is the home page's sections: Services, Industries, Approach, Team and Contact, each a place on it", () => {
  assert.deepEqual(siteNav.map((item) => item.label), ["Services", "Industries", "Approach", "Team", "Contact"]);
  assert.deepEqual(siteNav.map((item) => item.href), ["/#services", "/#industries", "/#approach", "/#team", "/#contact"]);
  // derived from the sections that ask for a place in the header, in the page's order, and nothing folds under an item
  assert.deepEqual(siteNav.map((item) => item.href), sections.filter((section) => section.nav).map((section) => sectionHref(section.id)));
  assert.ok(siteNav.every((item) => item.children === undefined));
  // every target is a section the page draws: the hero carries the first id, the home page the rest
  const drawn = `${readFileSync("components/site/home.tsx", "utf8")}\n${readFileSync("components/site/hero.tsx", "utf8")}`;
  for (const item of siteNav) assert.match(drawn, new RegExp(`id="${item.href.slice(2)}"`), `${item.href} has no section on the page`);
  // nothing the site had before is in it: no About, no Resources, no workspace by its old name
  const labels = siteNav.map((item) => item.label);
  for (const gone of ["About", "Resources", "Contact us", "Workspace", "Calculator", "Studio"]) assert.ok(!labels.includes(gone), gone);
});

test("the header shows the same items as the footer's list", () => {
  assert.deepEqual(primaryNav.map((item) => [item.label, item.href]), siteNav.map((item) => [item.label, item.href]));
});

test("the public pages are the home page and the address the closed site sent visitors to; the team's sign-in stands alone", () => {
  assert.deepEqual([...PUBLIC_PAGES], ["/", "/early-access"]);
  for (const path of ["/", "/early-access", "/early-access/"]) assert.equal(isPublicPath(path), true, path);
  for (const path of ["/contact", "/login", "/library", "/workspace", "/early-access/join", "/early", "/about", ""]) assert.equal(isPublicPath(path), false, path);
  // the early-access page was a bare page while the site was closed (ADR-0145); it carries the site's header and footer now
  assert.deepEqual([...BARE_PAGES], ["/login"]);
  for (const path of ["/login", "/login/"]) assert.equal(isBarePath(path), true, path);
  for (const path of ["/", "/early-access", "/workspace", "/contact"]) assert.equal(isBarePath(path), false, path);
  for (const path of PUBLIC_PAGES) assert.equal(isAppPath(path), false, path);
});

test("the email list's path is gone from the Worker: it runs first for the API and the moved pages only, and holds no list key", () => {
  const config = readFileSync("wrangler.jsonc", "utf8");
  assert.match(config, /"run_worker_first": \["\/api\/\*", "\/chat", "\/chat\/\*", "\/studio", "\/studio\/\*"\]/);
  assert.doesNotMatch(config, /early-access|RESEND/);
  assert.doesNotMatch(readFileSync("worker/index.ts", "utf8"), /early-access|RESEND|resend/);
});

test("the footer's links to the company's pages elsewhere are LinkedIn and X, and one without a full address is not shown (ADR-0077 amendment 60)", () => {
  assert.deepEqual(socialLinks.map((link) => link.label), ["LinkedIn", "X"]);
  // Whatever is filled in is a full https address on the page's own host, and is then shown; nothing else is.
  for (const link of socialLinks) assert.ok(link.href === "" || isSocialAddress(link), `${link.label}: ${link.href}`);
  assert.deepEqual(shownSocialLinks(), socialLinks.filter((link) => link.href !== ""));
  const linkedin: SocialLink = { label: "LinkedIn", host: "www.linkedin.com", href: "https://www.linkedin.com/company/example" };
  assert.deepEqual(shownSocialLinks([linkedin, { label: "X", host: "x.com", href: "" }]), [linkedin]);
  for (const href of ["", "https://www.linkedin.com/", "http://www.linkedin.com/company/example", "https://example.com/company/example", "https://www.linkedin.com/company/an example"])
    assert.equal(isSocialAddress({ ...linkedin, href }), false, href);
});
