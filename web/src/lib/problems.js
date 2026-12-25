// "Can it be built?": the problems build_check.py found in a version (manifest scene.versions[].problems).
//
// problems is a list of {kind: "overlap" | "floating", text, parts: [{submodel, line, part, colour, n}]}: empty when
// the version can be built, null (or no key at all) when it was not checked.

import { dedupe, entryFor } from './selection.js';

/** 'unchecked' | 'ok' | 'problems' for a version (null or undefined counts as unchecked). */
export function buildState(version) {
  const problems = version?.problems;
  if (!Array.isArray(problems)) return 'unchecked';
  return problems.length ? 'problems' : 'ok';
}

/** The version's problems as a list (none when it was not checked). */
export function problemsOf(version) {
  return Array.isArray(version?.problems) ? version.problems : [];
}

/**
 * The selection for a problem of `version`: one entry per MPD line of its parts (an entry covers every placed copy).
 * The brick index of the version, when known, adds the title and colour name the brick list shows.
 */
export function problemSelection(problem, version, index = null) {
  const entries = (problem?.parts ?? []).map((part) => {
    const brick = index?.find((b) => b.n === part.n && b.submodel === part.submodel && b.line === part.line);
    return entryFor(brick ?? part, version);
  });
  return dedupe(entries);
}
