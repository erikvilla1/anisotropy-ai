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
import type { IndustryFigure } from "@/lib/site-content";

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
