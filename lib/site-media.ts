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
import problemDirection from "@/public/assets/site/problem-direction.webp";
import problemDamage from "@/public/assets/site/problem-damage.webp";
import problemIndication from "@/public/assets/site/problem-indication.webp";
import problemWaiting from "@/public/assets/site/problem-waiting.webp";
import stepCutout from "@/public/assets/site/step-cutout.webp";
import stepCutoutDeep from "@/public/assets/site/step-cutout-deep.webp";
import stepPatch from "@/public/assets/site/step-patch.webp";
import stepTop from "@/public/assets/site/step-top.webp";
import wingBox from "@/public/assets/site/wing-box.webp";
import utProbe from "@/public/assets/site/ut-probe.webp";
import utProbeClose from "@/public/assets/site/ut-probe-close.webp";
import utGantry from "@/public/assets/site/ut-gantry.webp";
import tribarPhotograph from "@/public/assets/site/tribar-photo.webp";
import tribarLeft from "@/public/assets/site/tribar-photo-left.webp";
import tribarRight from "@/public/assets/site/tribar-photo-right.webp";
import tribarUp from "@/public/assets/site/tribar-photo-up.webp";
import tribarDown from "@/public/assets/site/tribar-photo-down.webp";
import analysis from "@/public/assets/site/repair-analysis.webp";
import ground from "@/public/assets/site/field-ground.webp";
import lines from "@/public/assets/site/field-lines.webp";
import type { IndustryFigure, PictureId, ProblemPicture, RepairPicture } from "@/lib/site-content";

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

/** The picture beside the problem's statement and beside each of its four lines (lib/site-content.ts names it by
 * `picture`; the lead's choice of 2026-12-14, "A picture for each problem", ADR-0228 amendment 7). Generated studio
 * renders on true black, as the others; none shows a customer's part or real damage. */
export const problemPictures: Readonly<Record<ProblemPicture, Render>> = {
  direction: { ...problemDirection, alt: "A bundle of carbon fibers, all running one way, fanning out at its end" },
  damage: { ...problemDamage, alt: "A carbon fiber panel with a small, shallow dent from an impact" },
  indication: { ...problemIndication, alt: "A carbon fiber panel with an area ringed in white paint marker, four ticks on the ring, and nothing to see inside it" },
  waiting: { ...problemWaiting, alt: "A single composite fin standing alone in the dark" },
  defend: { ...micrographWide, alt: "A carbon fiber laminate in section under a microscope, ply over ply" },
};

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

/** The hero's object (ADR-0228 amendment 6): the logo's triangle as a studio render, path traced as a moulded part in 2x2
 * twill carbon under a clear coat and soft boxes (scripts/site-tribar-render.py), and cut out, so it lies on the page's
 * ground without a frame. Nothing in it is a photograph of a real part. */
export const tribarPhoto: Picture & { alt: string } = { ...tribarPhotograph, alt: "A triangle of three square beams in carbon fiber, each beam passing behind the next" };
/** The same render with the studio's light moved one way across the picture. The page lays them over the first and shows
 * each as far as the pointer is that way (`lightAt`, lib/site-graphics.ts). */
export const tribarLights: Readonly<Record<"left" | "right" | "up" | "down", Picture>> = { left: tribarLeft, right: tribarRight, up: tribarUp, down: tribarDown };
/** The analysis drawn over the repair's last photograph: a stress field around the repair, in the brand's contour colours,
 * clear where there is nothing to show. */
export const repairAnalysis: Picture = analysis;
/** The same kind of field as fine white lines on a clear ground: the picture on the dark card under "Our own software".
 * Both fields are drawn by scripts/site-fields.py from the textbook solution for a plate with a round hole. */
export const fieldLines: Picture = lines;
/** The stress round a hole the shape of the logo's triangle, in the scale's colours and clear where it is the far stress:
 * what lies round the triangle on the screen the first window opens into (ADR-0228 amendment 10). Worked out and drawn by
 * scripts/site-fields.py; a decoration, not an analysis of any part. */
export const fieldGround: Picture = ground;
