// The types of a picture imported as a file (lib/site-media.ts, ADR-0228): its address, width, height and blur. Next writes the
// same reference into next-env.d.ts when it builds, but that file is not kept in the repository, so a type check run without
// a build (the Tests workflow's website job) would not know what a .jpg, .png or .webp import is.
/// <reference types="next/image-types/global" />
