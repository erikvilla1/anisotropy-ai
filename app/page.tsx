import { existsSync } from "node:fs";
import { join } from "node:path";
import Link from "next/link";
import { ArrowRight } from "lucide-react";
import { ClosingBand } from "@/components/closing-band";
import { HeroHandover } from "@/components/home/hero-handover";
import { HeroOutro } from "@/components/home/hero-outro";
import { ProductDemo } from "@/components/home/product-demo";
import { ScrollToExplore } from "@/components/home/scroll-to-explore";
import { SplitPicture } from "@/components/home/split-picture";
import { HeroVideoKeeper } from "@/components/home/hero-video-keeper";
import { releaseDay, releases } from "@/lib/changelog";
import { citedSources } from "@/lib/cited-sources";
import { curatedMaterials } from "@/lib/curated-materials";
import { physicsCardCount } from "@/lib/physics";
import { serviceHref, services } from "@/lib/services";
import "./home.css";

/** The hero clip's web copy (ADR-0069), written by scripts/hero-video.sh into public/media, where it and its poster are committed
 * since ADR-0069 amendment 1. A build without it shows the still photo instead. */
const heroVideo = existsSync(join(process.cwd(), "public", "media", "hero.mp4"));
// Plain HTML so the browser sees "muted" before React runs, which autoplay requires. Only a window 768 px wide or more, whose
// visitor has not asked for reduced motion, gets the source, so phones and those visitors keep the poster frame and download no
// clip; the page loads the clip's first frame and length at most until it plays.
const heroVideoHtml =
  '<video autoplay muted loop playsinline preload="metadata" poster="/media/hero.jpg" disablepictureinpicture tabindex="-1">' +
  '<source src="/media/hero.mp4" type="video/mp4" media="(min-width: 768px) and (prefers-reduced-motion: no-preference)"></video>';

/** What the library holds, counted from the library's own lists so the home page cannot say another number than the
 * library shows: its materials, its equations and the references it cites. */
const LIBRARY_COUNTS: readonly { label: string; count: number }[] = [
  { label: "Materials", count: curatedMaterials.length },
  { label: "Equations", count: physicsCardCount },
  { label: "References", count: citedSources().reduce((total, group) => total + group.sources.length, 0) },
];

/** The home page: the hero first (ADR-0076, ADR-0077), the product demo under it (ADR-0095), then bands on the mission, the
 * platform, the library and the changelog, and the closing band. The workflow, the roadmap and the team live on About (the team since
 * ADR-0077 amendment 73). */
export default function Home() {
  return (
    <main id="main">
      {/* The hero and the demo share one wrapper, so the hero can stay in the window while the page scrolls to the demo's stage
          and dim away as the first beat comes up through it (ADR-0095 amendment 4, components/home/hero-handover.tsx). */}
      <div className="home-opening">
      <section className="home-hero" id="overview" aria-labelledby="home-hero-title">
        <div className={heroVideo ? "home-hero-media has-video" : "home-hero-media"} aria-hidden="true">
          {heroVideo ? <div className="home-hero-video" dangerouslySetInnerHTML={{ __html: heroVideoHtml }} /> : null}
        </div>
        {/* The lens (ADR-0071) is hidden for now at the lead's request (amendment 1); `<HeroLens />` from components/home/hero-lens.tsx brings it back. */}
        {/* The words (ADR-0077 amendments 19, 27, 47, 51 and 74): one statement, written as a sentence, in the clip's lower
            left. The line that stood over it, the mark, the name, a hairline and the year, is gone since amendment 74: the
            header's logo says the name. The load-in (ADR-0070 amendments 1 and 4) types the statement in, and a text cursor
            blinks at its end (components/intro-text.ts). */}
        <div className="home-hero-stack">
          <h1 className="home-hero-title" id="home-hero-title" data-intro="type" data-outro="type" data-intro-caret="">
            One engineering platform
            <br />
            for composite theory
            <br />
            and real test data
            <span className="type-caret" aria-hidden="true" />
          </h1>
        </div>
        {/* Three seconds after the load-in the words are taken away and the clip plays alone (components/home/hero-outro.tsx). */}
        <HeroOutro />
        {/* Comes up at the foot of the clip once the words have left (ADR-0077 amendment 22). */}
        <ScrollToExplore />
        {/* The pause button of the clip, in its top right corner (ADR-0077 amendment 50); it keeps the clip playing until pressed. */}
        {heroVideo ? <HeroVideoKeeper /> : null}
        {/* The clip, or the still without it, stands in for footage of the team's own still to come, and says so in a small
            line under the header (ADR-0077 amendment 78). It stays while the hero's words come and go. */}
        <p className="home-media-note home-hero-standin">{heroVideo ? "This video is a placeholder" : "This photo is a placeholder"}</p>
        {/* Where the cohort meets, in the bottom left corner of the hero's box: in words, until written permission to show The
            Basement's mark is recorded (ADR-0081 amendment 2), with the cohort beside it (ADR-0077 amendment 28). It fades in
            with the load-in and out when the words leave (ADR-0070 amendment 4). */}
        <p className="home-hero-backed" data-intro="fade" data-outro="fade">
          The Basement, UC San Diego{" "}
          {/* The programme the team is part of (ADR-0081), beside the place that runs it (ADR-0077 amendment 28). */}
          <span className="home-hero-cohort">Fall 2026 Launchpad cohort</span>
        </p>
      </section>
      {/* The laminate calculator and its tour left the home page on 2026-11-13 (ADR-0095): a feature, not the product. Their
          components are kept, unmounted (components/home/laminate-hero.tsx, demo-tour.tsx); the full calculator is still at
          /calculator and in the workspace. */}
      {/* The product demo (ADR-0095 amendment 2): the coupon workspace in four beats, on black, a window tall, under the hero. */}
      <ProductDemo />
      <HeroHandover />
      </div>
      {/* The sections under the demo are bands of the section kit (app/sections.css, ADR-0077 amendments 11, 14 and 31), all
          on the light ground since amendment 33: after the demo's last beat the page is white. On this page a band's head is
          set as the demo's words are, in the middle (amendment 34, app/home.css). */}
      {/* Mission and Services are set side by side with a picture each (ADR-0077 amendment 37): Mission's words at the left
          and its picture at the right, Services the other way round. The picture is the hero's carbon weave for now, standing
          in for pictures still to come, and a small line in its corner says so (amendment 78). A picture is a picture and no longer a link (amendment 53, which ended amendment
          39's): the band's worded link is the one way to its page. Under a mouse's pointer, a crosshair over the picture,
          a small lens shows the photograph in the demo's colours (amendment 48, components/home/split-picture.tsx); the
          filter it draws through is the one below. */}
      <svg className="home-fea-filter" width="0" height="0" aria-hidden="true" focusable="false">
        <filter id="home-fea" colorInterpolationFilters="sRGB">
          {/* The photograph's light and dark alone, smoothed and stretched over the whole range, */}
          <feColorMatrix type="matrix" values="0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0.2126 0.7152 0.0722 0 0  0 0 0 1 0" />
          <feGaussianBlur stdDeviation="6" />
          <feComponentTransfer>
            <feFuncR type="linear" slope="2.9" intercept="-0.42" />
            <feFuncG type="linear" slope="2.9" intercept="-0.42" />
            <feFuncB type="linear" slope="2.9" intercept="-0.42" />
          </feComponentTransfer>
          {/* then through the demo's scale (lib/demo-wing.ts, RAINBOW): blue, cyan, green, yellow, red. */}
          <feComponentTransfer>
            <feFuncR type="table" tableValues="0 0 0 1 1" />
            <feFuncG type="table" tableValues="0 1 1 1 0" />
            <feFuncB type="table" tableValues="1 1 0 0 0" />
          </feComponentTransfer>
        </filter>
      </svg>
      <section className="band is-light home-blurb home-split home-mission" id="mission">
        <div className="band-head">
          <p className="band-label">Mission</p>
          <div className="band-statement">
            <h2>One record, from the layup to the test.</h2>
            <p>
              Composite structures are designed, analyzed, tested and built by different people with different tools, and the
              evidence gets lost between them. Anisotropy keeps those steps on one record, grounded in composite theory and
              real mechanical test data, so every answer comes with its assumptions and references.
            </p>
            <Link className="home-link" href="/about">
              Learn more about us <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </div>
        <SplitPicture />
      </section>
      {/* The step to the services (ADR-0077 amendment 34): the five by name, each a link to its page, and the way to all of them. */}
      <section className="band is-light home-blurb home-split is-flipped home-platform" id="platform">
        <div className="band-head">
          <p className="band-label">Services</p>
          <div className="band-statement">
            <h2>Five ways to use it.</h2>
            <p>
              The same coupon record feeds every service. Two are built, two exist in part, one is stated as planned; each
              page says which.
            </p>
            <ul className="home-services" aria-label="Services">
              {services.map((service) => (
                <li key={service.slug}>
                  <Link href={serviceHref(service)}>{service.title}</Link>
                </li>
              ))}
            </ul>
            <Link className="home-link" href="/services">
              Explore the services <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </div>
        <SplitPicture />
      </section>
      {/* The library (ADR-0077 amendment 77): one light grey band between Services and the changelog, where the team band
          stood until amendment 73. Its head spans the page, the label and the heading at the left and what the library
          holds from the halfway line, with the way to it; under the head, how much it holds, in large figures counted
          from the library's own lists (LIBRARY_COUNTS above). No value of any material is shown here: each is shown
          with its citation, on the library's page. */}
      <section className="band is-light home-library" id="resources">
        <div className="home-library-head">
          <div className="home-library-title">
            <p className="band-label">Resources</p>
            <h2>Every value, with its source.</h2>
          </div>
          <div className="home-library-text">
            <p>
              The library lists composite materials with their properties in English and SI units, and the equations of
              lamina and laminate analysis with their assumptions, each cited to the reference it comes from.
            </p>
            <Link className="home-link" href="/library">
              Open the library <ArrowRight size={16} aria-hidden="true" />
            </Link>
          </div>
        </div>
        <dl className="home-library-counts">
          {LIBRARY_COUNTS.map((item) => (
            <div key={item.label}>
              <dt>{item.label}</dt>
              <dd>{item.count}</dd>
            </div>
          ))}
        </dl>
      </section>
      {/* The changelog (ADR-0077 amendment 46): where the versions the team publishes are listed, each with its day, its
          name and what changed in it, line by line and tagged by kind. The list is lib/changelog.ts; it is empty until a
          version is published, and the band then says so. */}
      <section className="band is-light home-blurb home-feed" id="changelog">
        {/* The band is white (amendment 59), and its words stand on a card that is the pictures' lens at the card's size
            (amendment 77): the material photograph drawn through the demo's colours by the filter above, with the lens's
            fine mesh over it. The two layers are pictures only. */}
        <div className="home-feed-card">
          <span className="home-feed-view is-photo" aria-hidden="true" />
          <span className="home-feed-view is-field" aria-hidden="true" />
        <div className="band-head">
          <p className="band-label">Changelog</p>
          <div className="band-statement">
            <h2>Every release, and what changed.</h2>
            <p>{releases.length ? "Each published version, newest first." : "No releases published yet. Each version and what changed in it will be listed here."}</p>
          </div>
        </div>
        {releases.length ? (
          <ol className="home-changelog">
            {releases.map((release) => (
              <li key={release.version}>
                <div className="home-changelog-when">
                  <time dateTime={release.date}>{releaseDay(release.date)}</time>
                  <span className="home-changelog-version">{release.version}</span>
                </div>
                <div className="home-changelog-what">
                  <h3>{release.title}</h3>
                  {/* A kind and the change under it: a definition list. The kind's column is fixed, so every change
                      starts on one line down the list. */}
                  <dl>
                    {release.changes.map((change) => (
                      <div key={change.text}>
                        <dt>
                          <span className="home-changelog-kind" data-kind={change.kind}>
                            {change.kind}
                          </span>
                        </dt>
                        <dd>{change.text}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              </li>
            ))}
          </ol>
        ) : null}
        </div>
      </section>
      {/* The home page's closing band is dark grey, between the changelog's light band and the black footer (amendment 54). */}
      <ClosingBand
        dark
        label="THE NEXT LAYER STARTS WITH A QUESTION."
        heading={["Let’s define what", "comes next."]}
        action={{ label: "Contact us", href: "/contact" }}
      />
    </main>
  );
}
