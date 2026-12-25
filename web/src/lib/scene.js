// Scene tab helpers: which versions are on screen, and the preset camera views.
//
// The manifest lists scene.versions oldest first ({id, note, time, file, packed: {file, index} | null}); the newest is
// the last one. Renders are listed newest first.

/** The version on screen: the saved one while it is listed, otherwise the newest; null when there is none. */
export function shownVersion(versions, savedId) {
  if (!versions.length) return null;
  return versions.find((v) => v.id === savedId) ?? versions.at(-1);
}

/** The version shown beside it in compare mode: a listed version other than the shown one, or null. */
export function comparedVersion(versions, compareId, shownId) {
  if (compareId === null || compareId === undefined || compareId === shownId) return null;
  return versions.find((v) => v.id === compareId) ?? null;
}

export function newestFirst(versions) {
  return [...versions].reverse();
}

/** The id of the newest version when it differs from `seenNewest` (the newest one seen before), else null. */
export function publishedNewer(seenNewest, versions) {
  const newest = versions.at(-1)?.id ?? null;
  return seenNewest !== null && newest !== null && newest !== seenNewest ? newest : null;
}

// Directions the camera looks from, in three.js axes (y up) after LDraw's y flip: LDraw's front (-z) faces +z.
export const PRESETS = [
  { id: 'front', label: 'Front', direction: [0, 0.3, 1] },
  { id: 'back', label: 'Back', direction: [0, 0.3, -1] },
  { id: 'top', label: 'Top', direction: [0, 1, 0.002] },          // not exactly up: the orbit controls need a horizon
  { id: 'three-quarter', label: '¾', direction: [1, 0.8, 1.35] },
];

/** The camera position `distance` away from `target` along `direction`. */
export function presetPosition(target, distance, direction) {
  const length = Math.hypot(...direction);
  return target.map((t, i) => t + (direction[i] / length) * distance);
}

/** URL of a render's web-size copy (`thumb` for the strip, `screen` for the still); a render published before the
 * copies existed has only its full-size file. */
export function renderSrc(render, size) {
  return `/project/${render[size] ?? render.file}`;
}

/** The user's photos of the scene (scene.reference_photos: project-relative paths inside photos/), without repeats;
 * an empty list when there are none. */
export function referencePhotos(content) {
  const list = Array.isArray(content?.reference_photos) ? content.reference_photos : [];
  return [...new Set(list.filter((path) => typeof path === 'string' && path.startsWith('photos/')))];
}

/** The index of the photo on screen: the chosen one while it exists, else the first. */
export function photoIndex(photos, chosen) {
  return Number.isInteger(chosen) && chosen >= 0 && chosen < photos.length ? chosen : 0;
}

/** A photo's short name for its button: the file name without its folder and extension. */
export function photoName(path) {
  const file = path.split('/').at(-1);
  const dot = file.lastIndexOf('.');
  return dot > 0 ? file.slice(0, dot) : file;
}
