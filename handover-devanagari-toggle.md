# Handover: IAST ⇄ Devanagari display toggle for the Saktumiva editor

Paste this into Claude Code, started in your clone of `sushrutaproject/saktumiva2-editor`.

---

## The task

Add a button that switches the displayed Sanskrit text between IAST (as stored in the TEI) and
Devanagari. It is a **display setting only**: the TEI files stay in IAST and nothing in Devanagari is
ever written to disk.

## Where things stand (checked 2 Dec 2026)

- `main` is at **0.6.8** (changelog: "Saktumiva update"). PR #21 (one pāda per line, caesura starts a
  new line) is merged and must keep working in Devanagari.
- Front end: `src/saktumiva_editor/app/` — `index.html`, `main.mjs` (~2,500 lines), `style.css`.
  Server: `src/saktumiva_editor/server.py`. JS tests: `tests/js/*.test.mjs` (jsdom, `harness.mjs`).
  Fixtures: `tests/fixtures/` (Suśruta Śārīrasthāna, Rasendramaṅgala ch. 1).
- Text-size buttons A− / A / A+ sit in `<div class="textsize">` in `#passage-head` (index.html ~l. 58).
  Their setting is stored with `savePrefs({textSize})` → `/api/prefs` (per project, server side) and
  applied in `applyLayoutPrefs()` (main.mjs ~l. 1172–1199). Store the script setting the same way,
  e.g. `savePrefs({script: 'iast' | 'deva'})`.
- Reading view is built by `renderTEI()` (main.mjs ~l. 380). Each HTML text node is mapped to its TEI
  text node in `S.t2h` / `S.h2t`; word clicks, highlights (`paintHighlights`), "Add note at the
  selected word" and Edit text depend on that mapping and on character offsets.
- Serif font stack: `--serif` in `style.css` l. 4. No Devanagari font is listed.

## Pitfalls already found — read before coding

1. **Do not call the Saktumiva submodule's `lib/sanscript.mjs` with `'iast' → 'devanagari'` as is.**
   It treats IAST `e`/`o` as Dravidian *short* vowels and `ḷ` as the consonant ळ. Tested:
   `saṃyogaḥ` → `संयॊगः` (wrong, should be `संयोगः`); `kḷpta` → `क्ळ्प्त` (should be `कॢप्त`).
   Write a small Sanskrit-only converter in the editor (e.g. `app/deva.mjs`) with unit tests, or
   pre-map the input carefully. Cover at least: e/ai/o/au, ṛ ṝ ḷ ḹ, ṃ (and ṁ), ḥ, ẖ/ḫ if present,
   avagraha `'` → ऽ, `|` → ।, `||` → ॥, digits, word-final virāma, and conjuncts.
2. **Don't transliterate text node by text node.** A word may be split over several spans
   (lemma highlights, `<unclear>`, `<supplied>`, anchors). Converting the pieces separately gives
   wrong forms (`ka` + `i` → `कइ`, not `कि`). Convert whole words/runs and then map the result back
   onto the spans, or pick another approach that keeps vowel signs attached.
3. **Character offsets change.** IAST and Devanagari strings differ in length, so anything that
   uses offsets into the displayed text will break. Keep the `S.t2h`/`S.h2t` mapping and the
   click → apparatus jump working.
4. Lowercase input: Sanscript lowercases; check for capitals in the fixtures before relying on that.

## What I'd like (defaults — ask me if any of these is a problem)

- **Button**: in the `.textsize` group, a toggle labelled `अ` / `a` (or similar) with
  `aria-pressed` and a title such as "Show the text in Devanagari". Add a keyboard shortcut only if
  a free, obvious key exists — check the existing `keydown` handler first.
- **What switches**: all Sanskrit text shown for reading — centre panel, apparatus lemmas and
  readings, witnesses panel, passage-list snippets. Sigla, ids, labels and notes in English stay as
  they are.
- **What stays IAST**: Edit text mode, TEI source, the aligner, Split/Merge dialogs — anything where
  I type or where text is written back. Entering one of these shows IAST; leaving it returns to
  the chosen script.
- **Font**: when Devanagari is on, put a Devanagari face first, e.g.
  `"Noto Serif Devanagari", "Siddhanta", "Sanskrit 2003", var(--serif)`; check line height and size
  look balanced with A− / A+.
- **Persistence**: remembered per project via `/api/prefs`, like text size.

## How to work (my usual workflow)

1. Read the code paths above first; tell me in plain terms how you plan to handle pitfalls 2 and 3
   before writing much code.
2. Branch from `main`. Add tests: converter cases (pitfall 1) and a jsdom test that toggling
   doesn't change the TEI and that word click → apparatus still works.
3. Run the editor on the fixtures and take before/after screenshots (normal size and A+, a verse
   from Rasendramaṅgala 1.1 and Suśruta Śā 3.1.15, a prose passage, the apparatus). Show me them;
   a small comparison page like the one for PR #21 is welcome.
4. Changelog entry, then open a pull request. I merge it.
5. After I merge: bump the version (0.6.9), push to `main`, and give me the steps and release notes
   so I publish the release myself.

## Acceptance checks

- [ ] Toggle switches all reading text; toggling back gives exactly the original IAST.
- [ ] `git diff` on the project's TEI files is empty after toggling, saving and reopening.
- [ ] Pāda lines (caesura → new line) unchanged in Devanagari.
- [ ] Word click → apparatus entry still works; Add note / Edit text still act on the right word.
- [ ] Correct forms: संयोगः, कॢप्त, महाऽग्निः, भवति चात्र ॥, तत् च.
- [ ] Setting survives a restart of the editor.
- [ ] All existing tests pass (`tests/js`, `tests/python`).
