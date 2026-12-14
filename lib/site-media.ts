/** The public site's pictures, imported so the build gives each a hashed address under /_next/static/media (ADR-0228). That
 * folder is already let through the hosted site's sign-in (docs/walkthroughs/public-site.md), so the page's pictures load
 * for a visitor from the first deploy, before anything in Cloudflare is changed. The files themselves stay where they were,
 * under public/assets. */
import christopher from "@/public/assets/team/christopher-valerio.jpg";
import erik from "@/public/assets/team/erik-villa.jpg";
import tabassum from "@/public/assets/team/tabassum-zaman.jpg";
import jusung from "@/public/assets/team/jusung-park.jpg";
import kai from "@/public/assets/team/kai-saucedo.jpg";
import basement from "@/public/assets/partners/uc-san-diego-the-basement.png";
import microscopy from "@/public/assets/images/microscopy-1600.webp";
import fighter from "@/public/assets/site/fighter.webp";
import satellite from "@/public/assets/site/satellite.webp";
import rocketAft from "@/public/assets/site/rocket-aft.webp";
import tows from "@/public/assets/site/carbon-tows.webp";
import micrographWide from "@/public/assets/site/micrograph-wide.webp";
import stepCutout from "@/public/assets/site/step-cutout.webp";
import stepCutoutDeep from "@/public/assets/site/step-cutout-deep.webp";
import stepPatch from "@/public/assets/site/step-patch.webp";
import stepTop from "@/public/assets/site/step-top.webp";
import wingBox from "@/public/assets/site/wing-box.webp";
import utProbe from "@/public/assets/site/ut-probe.webp";
import utProbeClose from "@/public/assets/site/ut-probe-close.webp";
import utGantry from "@/public/assets/site/ut-gantry.webp";
import tribar from "@/public/assets/site/tribar.webp";
import tribarPhotograph from "@/public/assets/site/tribar-photo.webp";
import weaveTone from "@/public/assets/site/weave-tone.webp";
import weaveNormal from "@/public/assets/site/weave-normal.webp";
import weaveGrain from "@/public/assets/site/weave-grain.png";
import analysis from "@/public/assets/site/repair-analysis.webp";
import lines from "@/public/assets/site/field-lines.webp";
import type { IndustryFigure, PictureId, RepairPicture } from "@/lib/site-content";

type Picture = { src: string; width: number; height: number };

/** A portrait by the address lib/team.ts gives it. */
export const portraits: Readonly<Record<string, Picture>> = {
  "/assets/team/christopher-valerio.jpg": christopher,
  "/assets/team/erik-villa.jpg": erik,
  "/assets/team/tabassum-zaman.jpg": tabassum,
  "/assets/team/jusung-park.jpg": jusung,
  "/assets/team/kai-saucedo.jpg": kai,
};
export const basementMark: Picture = basement;
export const labMicroscopy: Picture = microscopy;

/* The loops are named to the build as files beside this module, so each gets a hashed address under /_next/static/media as
 * the pictures do. */
const loop = {
  fighter: new URL("../public/assets/site/fighter.mp4", import.meta.url).href,
  satellite: new URL("../public/assets/site/satellite.mp4", import.meta.url).href,
  rocketAft: new URL("../public/assets/site/rocket-aft.mp4", import.meta.url).href,
  tows: new URL("../public/assets/site/carbon-tows.mp4", import.meta.url).href,
  wingBox: new URL("../public/assets/site/wing-box.mp4", import.meta.url).href,
  utProbe: new URL("../public/assets/site/ut-probe.mp4", import.meta.url).href,
  tribar: new URL("../public/assets/site/tribar-photo.mp4", import.meta.url).href,
};

/** A generated studio render of a structure, on true black so it stands on the page without a frame. `video` is a silent
 * loop of the same picture in which only the light moves, and the still is its first frame, shown until the loop plays
 * and in its place where motion is not wanted. None shows a real aircraft, spacecraft or customer part (ADR-0228). */
export type Render = Picture & { alt: string; video?: string };
export const renders: Readonly<Record<IndustryFigure, Render>> = {
  aircraft: { ...fighter, video: loop.fighter, alt: "A fighter aircraft seen from above, in dark composite, lit from the top" },
  satellite: { ...satellite, video: loop.satellite, alt: "A small satellite with two solar arrays and a dish reflector" },
  fin: { ...rocketAft, video: loop.rocketAft, alt: "The aft end of a rocket body with four swept fins" },
};
/** Unidirectional carbon fiber tows under raking light: the band under the problem. */
export const carbonTows: Render = { ...tows, video: loop.tows, alt: "Carbon fiber tows running in one direction, a band of light across them" };

/** The photograph beside each service (lib/site-content.ts names it by `picture`). `laminate` is for a service that has
 * none of its own yet. */
export const servicePictures: Readonly<Record<PictureId, Render>> = {
  "step-patch": { ...stepCutoutDeep, alt: "A carbon fiber laminate with a round stepped cutout: ring-shaped ledges going down ply by ply" },
  wing: { ...wingBox, video: loop.wingBox, alt: "A section of a composite wing box with its upper skin cut away: ribs, spars and stringers inside" },
  nde: { ...utProbe, video: loop.utProbe, alt: "An ultrasonic probe on its wedge, coupled to a carbon fiber panel, its cable leading away" },
  laminate: { ...micrographWide, alt: "A carbon fiber laminate in section, ply over ply" },
};

/** The photograph for each step of the repair (lib/site-content.ts names it by `picture`). The cutout and the patch are
 * the same panel from the same place, so the one gives way to the other; the last step's is the picture the analysis is
 * drawn over, the repair seen from straight above. */
export const repairPictures: Readonly<Record<RepairPicture, Render>> = {
  scan: { ...utGantry, alt: "A scanning frame carrying an ultrasonic probe over a carbon fiber panel" },
  cutout: { ...stepCutout, alt: "A carbon fiber panel with a round stepped cutout, one ledge for every ply" },
  patch: { ...stepPatch, alt: "The same cutout with the first repair ply being laid in and the stack of patch plies beside it" },
  inspect: { ...utProbeClose, alt: "An ultrasonic probe's clear wedge on a carbon fiber surface, close up" },
  analysis: { ...stepTop, alt: "The stepped repair from straight above: concentric rings in a square carbon fiber panel" },
};

/** The hero's object as a studio photograph (ADR-0228 amendment 5): a generated render of the logo's triangle as a block
 * of carbon laminate, standing on the page's own ground colour. The still is cut out round the object and its shadow
 * with a soft edge, so it lies on the ground without a frame; the loop is the same picture with only the light moving,
 * and the page shows it through the still's own outline (components/site/hero.tsx). */
export const tribarPhoto: Render = { ...tribarPhotograph, video: loop.tribar, alt: "A triangle of three square beams in carbon fiber laminate, each beam passing behind the next" };
/** The object as the live scene draws it, at rest, as a still: what stands in the scene's place until it has drawn, and
 * where it cannot (the page shows the scene only when it is asked for: components/site/hero.tsx). */
export const tribarStill: Picture = tribar;
/** The carbon cloth the live object is made of, as the three pictures its material reads (scripts/site-weave.py draws
 * them): how much light each point gives back, the cloth's relief, and the way the fibers run. Sixteen tows each way. */
export const weave: Readonly<Record<"tone" | "normal" | "grain", Picture>> = { tone: weaveTone, normal: weaveNormal, grain: weaveGrain };
export const WEAVE_TOWS = 16;
/** The analysis drawn over the repair's last photograph: a stress field around the repair, in the brand's contour colours,
 * clear where there is nothing to show. */
export const repairAnalysis: Picture = analysis;
/** The same kind of field as fine white lines on a clear ground: the picture on the dark card under "Our own software".
 * Both fields are drawn by scripts/site-fields.py from the textbook solution for a plate with a round hole. */
export const fieldLines: Picture = lines;
