// Choices tab logic: Claude's decisions (manifest choices.decisions, newest first) and the user's answers
// (state.choices[id] = {picked: [option id], comment, own, key, time}).
//
// An option is pictures and/or a model, or a text option (`text`: a wording such as a tagline, shown large). A
// decision with `own: true` also has a "My own wording" field; its text is the answer's `own`. For a decision with one
// pick, own wording and a picked option exclude each other: writing clears the pick, picking clears the saved own
// wording (the page keeps the typed text in the field, marked "not used", until the next reload). With `many`, the
// own wording is added to the picked options.
//
// A decision carries a `key`, a fingerprint of its options. An answer counts only while its key matches: when Claude
// publishes other options under the same id, the earlier pick no longer applies and the decision is open again.

/**
 * {picked, comment, own, stale} of the user's answer to `decision`. A stale answer (other options) counts as none;
 * own wording counts only on a decision that offers it.
 */
export function answerFor(decision, answers) {
  const none = { picked: [], comment: '', own: '', stale: false };
  const answer = answers?.[decision.id];
  if (!answer || typeof answer !== 'object') return none;
  if (answer.key !== decision.key) return { ...none, stale: Boolean(answer.picked?.length || answer.own) };
  const ids = new Set(Array.isArray(answer.picked) ? answer.picked : []);
  return {
    picked: decision.options.map((option) => option.id).filter((id) => ids.has(id)),
    comment: typeof answer.comment === 'string' ? answer.comment : '',
    own: decision.own && typeof answer.own === 'string' ? answer.own : '',
    stale: false,
  };
}

export function isAnswered(decision, answers) {
  const answer = answerFor(decision, answers);
  return answer.picked.length > 0 || answer.own.trim() !== '';
}

/** How many decisions wait for the user (the tab's badge). */
export function waitingCount(decisions, answers) {
  return (decisions ?? []).filter((decision) => !isAnswered(decision, answers)).length;
}

/** How long (ms) a decision answered on this visit stays on top before it moves to "Decided". */
export const KEEP_MS = 4000;

/**
 * {open, done}: open decisions on top, answered ones in "Decided" below, both in the manifest's order (newest first).
 * A decision answered on this visit stays on top for a moment, so it does not jump away on the click: `kept` maps its
 * id to the time (ms) of the last change and it stays while `now` is less than KEEP_MS later, or while the user is
 * in it (`focused`: the id of the decision being typed in). Then it moves to "Decided" by itself.
 */
export function arrange(decisions, answers, kept = new Map(), now = Date.now(), focused = null) {
  const open = [];
  const done = [];
  for (const decision of decisions ?? []) {
    const changed = kept.get(decision.id);
    const staying = decision.id === focused || (changed !== undefined && now - changed < KEEP_MS);
    (isAnswered(decision, answers) && !staying ? done : open).push(decision);
  }
  return { open, done };
}

/** The kept entries still on top at `now` (an empty map ends the page's timer). */
export function stillKept(kept, now = Date.now()) {
  return new Map([...kept].filter(([, time]) => now - time < KEEP_MS));
}

/** The picked ids after clicking `id`: one decision -> just it; `many` -> it is added or removed. */
export function togglePick(decision, picked, id) {
  if (!decision.many) return [id];
  return picked.includes(id) ? picked.filter((p) => p !== id)
    : decision.options.map((option) => option.id).filter((o) => o === id || picked.includes(o));
}

/** {picked, own} after clicking option `id`: with one pick it replaces both the pick and the own wording. */
export function pickAnswer(decision, answer, id) {
  const picked = togglePick(decision, answer.picked, id);
  return { picked, own: decision.many ? answer.own : '' };
}

/** {picked, own} after writing `text` in the own-wording field: with one pick, a wording clears the picked option. */
export function ownAnswer(decision, answer, text) {
  return { picked: !decision.many && text.trim() ? [] : answer.picked, own: text };
}

/** The state patch that records an answer (`own` only on a decision that offers own wording). */
export function answerPatch(decision, picked, comment, time = new Date().toISOString(), own = '') {
  const answer = { picked, comment, key: decision.key, time };
  if (decision.own) answer.own = own;
  return { choices: { [decision.id]: answer } };
}

/** "Brown + Dark green" for the picked ids; a text option by its wording in quotes. */
export function pickedLabels(decision, picked) {
  return decision.options.filter((option) => picked.includes(option.id)).map(optionName).join(' + ');
}

/** The whole answer in words: the picked options and the own wording. */
export function answerLabel(decision, answer) {
  const parts = answer.picked.length ? [pickedLabels(decision, answer.picked)] : [];
  if (answer.own.trim()) parts.push(`My own: ${quoted(answer.own)}`);
  return parts.join(' + ');
}

/** “text” with typographic quotes. */
export function quoted(text) {
  return `\u201c${text.trim()}\u201d`;
}

function optionName(option) {
  return option.text ? quoted(option.text) : option.label;
}

/** Whether the option is a text option (a wording shown large, no pictures). */
export function isTextOption(option) {
  return typeof option.text === 'string' && option.text !== '';
}

/** Everything the lightbox can step through for one option: its pictures, then its model. */
export function views(option) {
  const out = (option.images ?? []).map((file) => ({ kind: 'image', file }));
  if (option.model?.packed) out.push({ kind: 'model', file: option.model.file, packed: option.model.packed });
  return out;
}
