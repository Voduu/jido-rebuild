# Jido Design Document

Draft 32 · 2027-01-02 · Basis for the rebuild of Jido (自動)

Status tags used throughout:
- **Decided**: stated by Devonte.
- **Proposed**: suggested by Claude, awaiting confirmation.
- **Open**: unresolved.

Reference implementation: github.com/Voduu/jido at commit `65acd37`, written entirely by hand. It serves as a behavior reference only (section 3).

## Changes in Draft 32

Dated 2027-01-02.

- The match rule of the vocabulary checker is decided. A word is known when its written form equals the written form of a deck word. For a word written in kana, the reading is also compared, and a kanji lemma also matches a deck word written in kana. The target word is found with the same rule. Of 2,080 deck sentences, 1,543 pass this rule, 1,561 pass the any-form rule of the prototype, and 1,405 pass a rule that requires written form and reading together (6.5, 6.6).
- The checker compares readings in hiragana. The tokenizer wrapper and the vocabulary builder convert them, the stored reading stays unchanged, and the sync stores readings and compares nothing (6.5, 11.2, 14.3).
- The vocabulary builder removes the tildes ～ (U+FF5E) and 〜 (U+301C), brackets with their contents, whitespace, and the marks 。、！？ with their ASCII forms from a stored expression before matching. It does not clean stored readings, and an empty reading never matches (6.5).
- A suffix that directly follows a numeral, such as a counter, is checked like any other word, and it counts as a content word in phrase matching. Every other suffix is skipped (6.6, 14.3).
- The checker replaces each stem of `checker_stems.txt` with 、 before it tokenizes, where the earlier text deleted it (6.5).
- Generation is refused when the deck has no known word, and `extra_known_words.txt` does not count. The server checks this on every route that runs the checker (`/generate`, and from slice 9 the sentence action and the sentence check) and answers 422 with a string `detail`, and it still starts with an empty table. The CLI makes the same check at its start, and the slice 8 list has a bullet for it (4.4, 6.7, 11.5, 13.1, 14.3).
- A retry continues the conversation with all earlier turns of the word, so `generate_reply` also takes a list of messages. An attempt with no text, or with only whitespace, adds no turn (6.6, 6.14, 14.3).
- Every thread that tokenizes uses its own fugashi tagger, the worker threads and the server threads that build the vocabulary, because one shared tagger gave wrong tokens with 10 threads (6.6, 14.3).
- A reply cut off by `max_tokens` counts as `invalid_json` and uses a retry, which resolves item 39 (6.14, 15).
- An invalid API key stays an accepted gap, item 47. The loop ends at the first API error, so the key costs one failed call for each word (15).
- Prompt v6 names a third list, the recent words, in a second system block that is left out when it holds no words. The words of an import file are a parameter of the vocabulary builder. The CLI passes them, and `/generate` sends none (6.5, 6.8, 6.13, 14.3).
- `extra_known_words.txt`, `checker_stems.txt` and `avoid_words.txt` are optional and read at startup, after the grammar list (6.5, 11.8, 11.10, 14.3).
- Each `/generate` request builds the prompt blocks and the checker lists, the phrase index included, from the database and the files loaded at startup. The lists have a fixed order, so equal inputs give an identical first block (6.6, 6.8, 11.5, 14.3).
- A kept sentence with the problem `no_span` is listed only in the group "Sentence highlight problem", with its unknown words on the same line. A card appears in every group that one of its steps names. The Sentences line has a part `kept with a highlight problem`, and each part after the first two prints only when its count is above 0 (12.2).
- When an API error ends the loop and an earlier attempt is kept, the main sentence line describes the kept attempt, and the API error is a line under it (12.3).
- The table of the generate response has a new row for a sentence kept with unknown words, and its API error row covers a kept earlier attempt. The lines under a step stay in the detailed log of the CLI and are not in the response (4.4).
- A script fills the deck mirror from every note of the Anki export, notes of the old type included, until the first sync from the add-on replaces every row. It takes the reading from the Reading field only, so a note with an empty Reading matches by written form only (4.6, 6.5, 6.7, 11.2, 11.10, 14.3).
- When the server refuses a request of the sentence action or the sentence check because the deck has no known word, the add-on shows the server's message in its one-line message window, writes nothing, and lists no note (10).
- The pass-rate check uses Quartet 12 seed 2 and a new, saved draw of 30 Quartet 11 words. It is a script that Devonte runs by hand. The v4 result was measured with the prototype checker, so a drop can come from the checker and not from the prompt (11.10, 14.3, 15).
- Item 45 states that a call that times out leaves the sentence fields empty only when no earlier attempt is kept (15).

## Changes in Draft 31

Dated 2027-01-01.

- Slice 6b is recorded as finished. The suite stands at 3809 passed and 158 deselected, and the image is built and was run on Unraid (11.8, 14.3).
- The startup order is recorded as built: the four dictionary files load first, then `kanji_overrides.txt` when it exists, then the grammar list. A `known_grammar.txt` with no grammar point stops the start (11.10, 14.3).
- An edit to a file that startup reads takes effect after the container restarts. This covers `jido.toml`, the grammar list, the override file and the dictionary files (6.2, 9, 11.7, 11.10, 14.3).
- The route contract is written out: the two forms of a 422, the strict request models, the option fields of each decision kind, the status codes of each route, and the plain-text body of a 500 (4.4, 11.5).
- The server always sends `this_run` as `false` and keeps no list of the words made in the current run. The same-run check belongs to the CLI. A note whose Reading is empty in the mirror is not found as a duplicate, and this is accepted (4.4, 4.6).
- The old-note conversion gets a step that adds the tag `old-note`, the order of the note type change first and then the cleanup on the Expression field, and "Sync known words now" after the regeneration (10, 14.3).
- The image is no longer described as Proposed, the UniDic version is kept in three places that change together, and the data folder must be owned by `99:100`. The database on the `/mnt/user` path gave no lock error, and `/mnt/cache/appdata/jido-data` is the fallback. The Dockerfile and `.dockerignore` are in the repository tree (11.4, 11.8, 11.10).
- The backup check of slice 6b was done with a manual Appdata Backup, and the scheduled backup does not hold the slice open (14.3).
- Two encoding cases are an accepted gap, item 52 (15).

## Changes in Draft 30

Dated 2026-12-31.

- The sentence call limits are built: a timeout of 30 seconds with 5 retries, and a default `max_tokens` of 2500 (6.14, 11.7).
- `scripts/save_api_replies.py` uses `max_tokens` 2500, and the saved replies stay as they are (14.6).
- The wording about the tests is corrected: the settings default and the tests that pin it were changed (6.14).
- Item 45 is resolved: with the 30 s timeout the SDK no longer refuses a large `max_tokens` (15).
- The connect limit of the sentence call stays at the SDK's default of 5 seconds, and the estimate for a server that never accepts the connection is per network address (6.14).

## Changes in Draft 29

Dated 2026-12-31.

- The add-on holds only the `Resolved` values, and `/generate` rebuilds the card data from them with `build_card_data` (4.4, 14.3).
- The resolve example shows a real response, and the `extras` and the payloads of `no_match` and `skipped` are described (4.4).
- The generate response is described, with a failure table and the rule that an empty sentence or an empty sentence audio fails the add-on's sentence step, while the expression audio is separate (4.4, 10, 14.3).
- Slice 6b builds three routes: known-word sync, `/resolve` and `/generate`. The other add-on routes come in slice 9, and there is no recent-words route. The statuses 200, 422 and 500 are set, one `CardPool` serves all calls, and the server sets no request timeout (4.4, 11.5).
- The shared secret arrives with slice 9, and a spend limit is set in the Anthropic Console before then (11.5, 15).
- The stable data file names apply from slice 6b, with no fallback to the old names (11.7).
- The container runs one uvicorn worker process as user `99:100` on port 8420, and the image is described as Proposed (11.8).
- The server runs the migrations at start, and the backups go in the data folder (11.9, 11.10).
- `src/jido/startup.py` loads the data files and builds `Deps` (11.10). The slice 6b done-when list is rewritten to match (14.3).
- Slice 7 passes the `Deps` with each `submit` call, so a sync reaches generation without a restart. In slice 6b the known-word list is empty (14.3).
- The add-on limits its open generate calls with its own setting `max_open_generate_calls` (10, 14.3).
- Slice 9 gets notes on open generate calls, the SSML function, sentences for words with no entry, and the shared secret (14.3).
- The finished futures that the pool keeps are an accepted gap, item 51 (15).
- The system prompt gets two blocks in slice 7: a cached one, and one after the cache marker for the recent words and the words of the imported file (6.5, 6.8, 6.14, 14.3).
- The Anthropic client gets a timeout of 30 seconds without a reply and keeps 5 retries, with a worst case of about 195 s for one word. It is built in a fix branch (6.14).
- The default `max_tokens` changes from 4000 to 2500, on the same fix branch (6.14, 11.7, 15).
- When the sentence step of the sentence action fails, Pitch Type and Pitch Accent stay as they were (10, 14.3).
- When the sentence step of the browser button fails, the other fields are still written, Pitch Type and Pitch Accent included, and Devonte runs Recolor on all the notes listed as Failed (4.4, 10, 14.3).
- Recolor refuses a note whose Pitch Type is not a single digit from 0 to 4, a blank included, and its summary dialog keeps the groups of section 10 (10, 14.3).
- The Failed group of the add-on's log gets the button that opens its notes in a browser search (10).
- `scripts/save_api_replies.py` changes its `max_tokens` to 2500 on the same fix branch, and the saved replies stay (14.6).
- The four data files move to `data/dictionaries/`, and three of them are renamed (11.7, 14.3).
- Only the entry, reading and sense decisions are taken automatically, and the keys for skip and continue are described (4.4).

## Changes in Draft 28

Dated 2026-12-23.

- Slice 6a is recorded as built: `CardPool`, `generate_and_record`, `generate_sentence`, `assemble_card`, `DeckMirror`, and `Deps` with the finished system prompt. The suite stands at 3777 passed and 158 deselected. Slices 6b, 7 and 8 get the notes that follow from it (14.3).
- Every add-on call that sends a stored field sends it raw, and the server converts each field once, at the entry of the route. `/resolve` converts `word`, `/generate` converts nothing, and it checks only the entry, the sense number and the reading (4.4, 5.1, 6.5, 10, 11.5, 14.3).
- The server runs the refusal checks of the sentence action, and the add-on tells it whether the Audio field is empty. Audio from the reading sends the Expression and the Reading (10, items 6 and 8).
- The run log: the "Audio failed" group, the line forms, the counting rules, the "=== Detailed Log ===" heading, the blocks of no-match and skipped words, the issue list, and the proposed log file name (12.2, 12.3, 13.1).
- Attempt rows hold the model's text as written, and one write is one word's rows. No endpoint takes log writes (11.2, 11.4, 11.5).
- An empty sentence is `missing_field`, a sentence that cannot be encoded as UTF-8 is `invalid_json`, and the order of the reply checks is recorded (6.6, 11.2).
- The layout tree lists the modules as built and marks the planned files (11.10).
- Audio: the live test with 10 threads, one synthesizer shared by the workers, and the write through a temporary file (8).
- Seven accepted gaps are added as items 43 to 49 (15).
- After the code review, the Repeats gap for a word with a stripped する or な, where one entry creates a card and another is skipped, is added as item 50, and item 47 now says that a set but invalid API key is not caught before the batch (12.2, 15).

## Changes in Draft 27

Dated 2026-12-23.

- Slice 6 is split in two branches. Slice 6a holds the database and migrations, the deck mirror, the generation log, card assembly, the run log and the per-word pipeline with its worker pool. Slice 6b holds the HTTP routes, the container on Unraid and the Appdata Backup check, and it comes before the add-on. The done-when list is split to match (11.10, 14.3).
- The sentence step of slice 6a makes one attempt per word with the structural check of the reply and no vocabulary checker. The step sits behind one function that the slice 7 loop replaces, and the known-word list is a parameter of the pipeline. The pipeline runs without the checker as a path used by tests and live checks, and the empty-set guard arrives in slice 7 (6.7, 14.3).
- The pipeline boundary is recorded: `generate_card(resolved, card_data, deps)` returns a `CardResult` with the `ExportCard`, the step outcomes and the attempt rows, the pool collects the results, `jido.runlog` builds the log text and writes it with `write_log(path, text)`, and the front end chooses the paths and calls `write_package` (14.3).
- An `anthropic.APIError` or a failed audio call marks its step ✗ and the card is still made. Any other exception propagates through `future.result()`. The "No sentence" group also covers an API error, and a word with no sentence skips the sentence audio call (6.6, 12.2, 12.3, 14.3).
- An `anthropic.APIError` that remains after the SDK's retries writes an attempt row with empty `japanese` and `english` and the new problem code `api_error`. The slice 7 loop ends on an API error with no further attempt and no `sentence_retries` retry used, and the keep order of 6.6 applies to the attempts already made. The `api_error` row carries the number of the failed attempt, with `kept` 0 when an earlier attempt is kept and `kept` 1 when no attempt returned both sentences, so every created card has a kept row and adds its target to the recent-words window. In slice 6a the `api_error` row is the kept row with `attempt_number` 1. The reply reader keeps its three codes. The detailed log has the sentence lines of the single slice 6a attempt, the API error line is the same in slice 7, and the Sentences line of slice 6a leaves out the parts that need the checker or a retry. From slice 7 on, generation never runs without the checker. Slices 6a and 7 each get a done-when item for the API error (6.6, 6.7, 6.14, 11.2, 12.2, 12.3, 14.3).
- The detailed log lists the words in input order (12.3).
- The deck mirror stores the Expression and the Meaning as field text, the field-text function lives in a core module, and the duplicate check stops unescaping deck notes (5.1, 14.3).
- Slice 6 attempt rows store `unknown_words` as NULL, and `attempt_number` and `kept` are always 1. The schema uses CHECK constraints and INTEGER types (11.2).
- Slice 6a adds the settings `worker_count`, `model`, `max_tokens`, `timezone` and `window_days` (11.7).
- The prompt version is the constant `PROMPT_VERSION`, and one function formats the JMdict version with its dictDate (6.13, 11.2).
- The run log has its own language-neutral step record (11.10, 14.3).

## Changes in Draft 26

Dated 2026-12-22.

- Slice 5 is recorded as built. `build_model()` in `jido.export.model` returns the note type from the five shipped files, `write_package` and `deck_id_for` in `jido.export.package` check every card and then write the `.apkg`, `genanki==0.13.1` is pinned in `pyproject.toml`, and `scripts/make_sample_apkg.py` builds the 登る sample. `deck_name` is a `Settings` field with the default `DEFAULT_DECK_NAME`. The suite stands at 3632 passed and 158 deselected (5.2, 5.3, 11.7, 11.10, 14.3).
- `model_css.txt` drops rules that no template uses: both `.screenshot img` blocks, four unused custom properties, two selectors that a broader selector in the same rule covers, and a commented-out `.expression::after` rule. The four template files stay byte-for-byte copies of the reference (5.2, 14.3).
- The hand checks of 2026-12-22 are recorded: the sample import in a spare profile, the second import of the same file, the import of the cleaned CSS over the existing Jido Model, and the debug-console comparison of the live note type with the repository files. Open item 42 is resolved (5.3, 14.3, 15).
- The accepted gaps are recorded: the export does not check audio file names across cards, genanki leaves its temporary collection file after every export, a failure after the checks leaves a partial output file, and `_silence.mp3` stays in the Anki media folder (5.2, 5.3, 14.3).
- The Reading filters are recorded: Card 1's front uses `kanji:Reading` and `furigana:Reading`, and both backs use `furigana:Reading` (5.2).

## Changes in Draft 25

Dated 2026-12-22.

- The card templates are named "Card 1" and "Card 2", and the five template and CSS files are copied unchanged from the reference into `src/jido/templates/`, with no fallback for a missing file. The `furigana:` filters on Expression, Sentence and Notes stay. Card 2's `_silence.mp3` lives in Devonte's Anki media folder and the export does not ship it (5.2).
- The note type keeps its ID, name, field names and order, and template names. Anki's import matching by ID and name, the "Update notetypes" import option set to Never because genanki 0.13.1 marks the note type as newer on every export, the deck ID taken from the deck name as in the reference, and genanki's default note GUID are recorded. The CSS tidy waits for a spare-profile import test (4.6, 5.3, 15).
- Slice 5 adds `deck_name` to `Settings` with the default `日本語：単語` (11.7).
- The tree lists `scripts/make_sample_apkg.py` and the five files under `templates/` (11.10).
- The slice 5 done-when list is decided: an export function that takes finished cards, checks every audio path and sound tag before it writes, and writes straight to the output path, a read-only check of the live note type in Anki's debug console (run by hand 2026-12-22), the sample `.apkg` import with 登る, its sentence and the saved clips, the second import, the unchanged templates and CSS, the `genanki` 0.13.1 pin with its partial-file behavior, and the `deck_name` setting (14.3).
- Open item 42 is added: a changed-CSS import tested in a spare profile decides whether the CSS tidy is made (5.3, 14.3, 15).

## Changes in Draft 24

Dated 2026-12-22.

- Slice 4 is recorded as built. The settings `voice`, `audio_retries` (default 3) and `audio_first_wait_seconds` (default 1.0) are read from `jido.toml` (8, 11.7).
- `synthesize` in `jido.audio.synthesis` retries every failed synthesis, a 429 included, up to `audio_retries` times after the first attempt, with waits of `first_wait * 2 ** (n - 1)` before retry n and no wait after the last attempt. A completed result without audio and a `RuntimeError` from the SDK count as failed attempts, and other exception types propagate. After the last retry it returns no audio and the last error text, and the empty Audio field and the failed-step log are checked in slice 6 (8, 14.3).
- The sentence audio text strips HTML tags first and then unescapes HTML entities, and 699 of 704 deck notes with a `jido-` name reproduce their stored name (5.1, 8).
- `write_audio` in `jido.audio.files` writes a file under its `jido-` name and replaces an existing one. It does not create the `audio/` folder, and the code that runs the batch creates it (11.10).
- The two saved clips, `scripts/save_audio_clips.py`, the fakes with a canceled `TooManyRequests` result, and the hand-run live test of 60 calls from 5 threads are recorded. The live test was run by hand on 2026-12-22: every call returned audio with no error, and the run took 8.12 s. The saved clips are committed, and Appendix A copies the current "Secrets and data" rule (8, 14.3, 14.6, Appendix A).
- The clip-length check is dropped, because the reference had none and no bad clip has turned up in the deck (8, 14.3, 14.6).

## Changes in Draft 23

Dated 2026-12-20.

- The sentence call is recorded: `make_client` and `generate_reply` in `jido.sentences.call`, one call with a cached system block, no retry loop in the module, and the SDK's own retries (pinned `anthropic==2.23.0`, raised from 2 to 5 retries) meeting the 6.14 line on 429 and `retry-after`. Sonnet's thinking block, the first-text-block rule, `max_tokens` 4000, and the three problem codes are restated (6.14).
- Prompt v5 adds one bullet that allows katakana loanwords to the vocabulary scope section, accepted 2026-12-20, and no test pins the whole prompt text. A v6 test line about hearing the sentence was tested and rejected, which closes its 6.10 item (6.10, 6.13).
- The saved replies, the replay tests and the live test are recorded: `scripts/save_api_replies.py`, three fixtures for 登る, `test_saved_replies.py`, and `test_sentence_call_live.py`. The rebuild has no `.env` loader yet (14.6).
- The first-attempt pass-rate comparison with v4 needs the vocabulary checker and moves from slice 3 to slice 7. The 30-sentence review was done by hand (14.3).
- The review of v5: three runs of Quartet 12 seed 2 (Sonnet v5, Sonnet with the v6 test line, Opus v5), tagged by ear, with findings on 同士, noise between runs, words no sentence reveals, and repeated scenes (6.13).
- Model and cost: the default stays `claude-sonnet-5-5`, Opus 5.5 was tested and stays available, Fable 5.2 was not tested, and prices and per-run cost estimates are recorded (6.13).
- Open items 38 to 41 are added: the pass-rate comparison at slice 7, `max_tokens` and repeated `invalid_json` handling at slice 7, an optional `.env` loader, and a code-side setting word (15).

## Changes in Draft 22

- The target check on the highlighted span is removed (4.4, 5.1, 5.4, 6.6, 6.9, 10, 11.2, 12.2, 12.3, 14.3, 14.5), and the rule that a kept sentence must contain the target goes with it. The structural check of a reply keeps three problem codes: `invalid_json`, `missing_field`, and `no_span`. Evidence kept as history: one card with a wrong highlight is on record (6.11), and the review of the 210 sentences of the v3 and v4 runs lists no wrong Japanese highlight (6.13).
- The keep order in 6.6 item 6 has three outcomes: the reply with valid structure and the fewest unknown words, then a reply with both sentences and a missing span, then an empty card.
- Tokenizer setup (6.6): `fugashi` 1.5.2 and `unidic` 1.1.0 are pinned (dictionary 3.1.0+2021-08-31, 775 MB after `python -m unidic download`), and CI restores the dictionary from a cache.
- `jido.sentences` is classified as Japanese-specific code (11.10, Appendix A).
- The grammar file (6.2): the seed script copies the grammar lines unchanged, so one repeated point (`～ましょう (let's...)`) stays in the 179, the loader ignores a leading byte order mark, and Devonte edits the file by hand afterward.

## Changes in Draft 21

- A card holds one sense (4.3, 4.4, 5.1, 6.13). Multi-sense cards, the follow-up prompt that asked which sense the sentence is generated from, `allow_multiple`, `sense_for_sentence`, and `sentence_meaning` are removed, and the resolved object carries `sense_number` in place of `sense_numbers`. A second sense of a word is a second card (4.6), and each card gets its own sentence.
- "Enter my own meaning" is removed (4.3, 4.4, 5.1, 10, 13.1). A meaning the dictionary does not give is edited in Anki afterward, and the add-on's sentence action (10, item 8) regenerates the sentence from the edited Meaning.
- Skip is offered at the entry, reading, and sense prompts (4.3). A skipped word creates no card, and the log lists it under "Skipped" with the stage (12.2). The duplicate prompt keeps skip as its default (4.6), and a skip at the pitch prompt makes the card with no pitch (4.3).
- The duplicate check reads a stored Meaning as a whole, and the split on " / " is removed (4.6). A Meaning counts as a JMdict sense only when it equals a sense's text, and any other Meaning is free text under the 4.6 rule.
- The entry prompt stays (4.3). The figures measured on 2026-12-19 are kept as history: 421 of 3,096 matched textbook words (13.6%) and 297 of 2,337 matched export notes (12.7%) belong to two or more entries. For the 71 export notes that could be tied to an entry, the first entry in display order was the right one 64 times and a later one 7 times. The inputs were data/temp/Genki.txt and Quartet.txt (3,439 words) and the 2,463-note export.
- The "add a new sense to the existing card" action is not planned, because a second sense is a second card (4.6, 15, item 8).

## Changes in Draft 20

- The kana fallback and its card-form rules are removed (4.2). Kana input that the first lookup does not match goes to the no-match list as typed, and the user types the word with its kanji. The figures measured for it are kept as history: 109 of 3,432 textbook words reached it, 39 of 1,225 words in Quartet chapters 4 to 12, and 19 notes of the 2,463-note export. The card-form rules drafted for it (a sense filter, the first kanji spelling the reading and sense allow, and kana kept for a reading with no kanji spelling) are dropped with it.
- The `expression` field of the resolved object is not added. `user_input` is the Expression on the card (4.4, 5.1, 8, 10).
- The duplicate check keeps comparing Expression text, so a word that the deck stores in one script and a list writes in the other script is not matched, and this is accepted (4.6).
- The 19 notes of the export with a kana Expression for a word that the first lookup does not match are edited by hand once (10, item 1 and 15, item 19).

## Changes in Draft 19

- Pitch lookup (7): the four-step lookup order, with step 4 limited to a kana spelling that belongs to one JMdict entry. Measured over 516,423 pairs, the steps give 107,940, 103,418, 17,096 and 286 results, and 287,683 pairs find no row. The known limit of step 3 is recorded, and a row whose downstep exceeds the mora count counts as missing.
- Pitch Type and the SVG (7): the type rules from the downstep and the mora count, the mora rules, and the diagram layout. The SVG text and the type match the reference implementation for the 1,818 deck notes with pitch data.
- Card form for kana-fallback input (4.2): three rules. A sense restricted to kanji spellings the chosen reading does not go with is hidden, the card shows the first kanji spelling that the chosen reading and sense both allow, and a reading that goes with no kanji spelling keeps the kana. The combinations of entry, reading and sense are measured (15, item 36): in the kana fallback, rule 1 hides 20 combinations whose reading goes with some kanji spelling (30 overall) and 9 whose reading goes with none (41 overall). Not built yet. Removed in Draft 20.
- Duplicate check (4.6): a note stored in kana before the rebuild is not matched to a new card that shows a kanji spelling, and this gap is accepted. Removed in Draft 20.
- Review fixes (4.2, 4.4, 4.6, 5.1, 6.5, 10, 11.2): field text is defined once (5.1), and every comparison with or use of a stored Expression or Meaning, the browser button included, points to it. `user_input` is the typed form the lookup matched, so it holds the stem after a stripped する or な. The duplicate check compares against the notes of the configured note types that the deck mirror holds, and the accepted kana gap affects only notes from before the rebuild, because the rebuild makes no deck cards until the whole program is finished (the kana gap is removed in Draft 20).
- Browser button (10, item 1): regeneration can rewrite a kana Expression to a kanji spelling, and the summary dialog lists such notes in an "Expression changes" group with the old and the new Expression (15, item 19). Removed in Draft 20.
- Audio, pitch and the target (4.3, 6.6, 6.9, 7, 8, 14.1): the expression audio, the pitch prompt, the pitch measurements, the checker's target rules and the target check name the Expression on the card in place of the typed form.
- Expression in the resolved object and the audio file name (4.4, 5.1, 8, 10): the resolved object gains an `expression` field, the Expression on the card chosen during resolve, and generate uses it and never derives the Expression again. The expression audio file name is the SHA-1 of `Expression_reading` in place of `user_input_reading`, so two kana-fallback cards with the same reading and different kanji spellings get separate files, and every other card keeps its file name. Removed in Draft 20: the `expression` field is not added, and the file name keeps `Expression_reading` with the typed form as the Expression (8).
- Pitch decision (4.3, 4.4): the request, the range from 0 to the mora count, the order after the other choices, `downstep` in the choices and `manual_downstep` in the resolved object. An invalid answer at any prompt is asked again, and choices that reach the core directly raise an error.
- Log (12): a skipped pitch is marked – and is not a data gap. The Data gap group covers furigana only, with the full-dictionary figures, and 12.3 lists the step wordings.
- Notes and escaping (5.1, 9, 10): the Notes field holds the `jido-pos` and `jido-kanji` blocks, each with its own bottom margin, and the Expression and Meaning fields are HTML-escaped. The kanji block markup and the override file rules are settled, and the add-on gains a one-time Notes wrap.
- Reading conversion (6.5): the base rule, tag and entity handling, and the script of kana outside the brackets.
- Data file names (11.7, 11.10): `jmdict.json` and `kanjidic2.json`, with the version and dictDate read from each file.
- Attributions (16): the Kanjium entry names `accents.txt` and its credit line.
- The 128 entries from an earlier dictionary scan are replaced by measured figures (7, 12.2).
- Slice 2 is finished (14.3), and its golden examples are listed (14.1).

## Changes in Draft 18

- Avoid words (6.5): the exemption for the card's target word is Decided, and the sentence about known words is reworded.
- Second review of Draft 18 (2026-11-30): reading and sense restrictions (4.2, 14.1, 14.3); SQLite concurrency, the atomic snapshot, the last sync time and the stale-mirror statement (10, 11.2, 11.4, 13.1, 14.3); failed steps and audio transfer in the add-on (8, 10, 14.3); HTML escaping of outside text (5.1, 13.2); a 30-sentence review in slice 3 (14.3); the audio retry wording (8); the backup checks (10, 14.3).
- Repository layout (2026-12-02): 11.10 shows the layout that Claude Code proposed in slice 1 and Devonte approved, and 14.4 sets the export format for the parity test.
- Sentence check (2026-12-02): a ninth add-on action tags the notes whose sentence has words outside the known set and reports the unknown words by frequency (10, item 9, 11.5, 14.3).
- Another review of Draft 18 (2026-11-30): the write window is the progress window that `CollectionOp` shows by default, verified in slice 9, with an own application-modal dialog as the replacement (10, 14.3, 15). A fallback sentence must contain the target or an accepted form of it, and a reply without the target gives an empty card (6.6, 12.2, 12.3, 14.3). The recent-words window counts each expression and reading pair once, and a generation that never became a card stays in the window as an accepted limitation (6.5, 11.2, 14.3).
- Further review of Draft 18 (2026-11-30): every created card contributes its target to the recent-words window (6.5, 11.2). Structural failures of a reply use the retries, and the kept attempt follows an order: valid structure, then a flagged sentence with a highlight problem, then an empty card for the add-on's sentence action (6.6, 6.9, 11.2, 12.2, 12.3, 14.3). The add-on saves audio after the final check and uses the file name that Anki returns (8, 10, 14.3, 15). The final check compares field contents and runs with the write in one operation behind a modal write window (10, 14.3, 15). The explanation of the dropped `settings` table is updated (11.2).
- Recent-words window (6.5, 11.2): the window holds the target words of recently generated cards (the `word` and `reading` columns of kept rows), and the words that appear inside sentences no longer count. The `sentence_words` column is removed.
- Audio (8): the `<phoneme>` listening test is done. A `'` downstep marker does not change the pitch of ja-JP-NanamiNeural, and the tag controls the reading (札). Expression audio stays on `<sub alias>`, and sentence audio gets no `<phoneme>`.
- Extra-known words (6.5): the starting list is 41 words after Devonte's review. The file is `extra_known_words.txt` in the outputs of the design chat.
- Add-on dialogs (10): one reused question window per run, highlight then Enter, keys 1 to 9, `S` and `M`, a pitch prompt with links to OJAD and Bunpro, a duplicate prompt with Skip as the default, a non-modal progress display, the summary and info windows, and the menu layout (now Decided).
- Decision payloads (4.4): an optional `suggested` field, which subtitle import accepts automatically (13.2).
- Subtitle and text import (13.2, new): tentative defaults, revisited when the feature is designed. The LLM picks the entry, reading and sense with no prompts, and only a word it marks unsure prompts.
- Open questions: items 14, 16 and 29 are resolved. Nothing is open before the build (15).
- Appendix A (`CLAUDE.md`): one line tells Claude Code to find a section by its numbered heading with grep and read that range.

## Changes in Draft 17

- Claude Code setup (14.7, new): a Stop hook that runs `ruff check`, `ruff format --check` and `pytest` in full after every turn, deny rules for secrets (the `data/` folder stays readable), allow rules for `ruff`, `pytest` and read-only git commands, Manual permission mode as the default, `/code-review` in a fresh session before every pull request, and one `CLAUDE.md`.
- Appendix A (`CLAUDE.md`): the finish check mentions the Stop hook, and the Git workflow gains the review step. Section 14.3 working rules gain the same step.
- Open questions: item 33 is resolved (15).

## Changes in Draft 16

- CLI (13.1): one `jido` command with `--deck` and `--output`, and a session loop with the commands `import <file>`, `status`, `export` and `exit`. A list of the words that failed prints at the end of each import, and `status` prints it for the whole session. `exit` asks about unexported cards. The screen uses colors, a word header with a counter, and a live bottom line. The slice 8 list is updated (14.3).
- Settings: `deck_name` is added to `jido.toml`. The `data_dir` setting is removed, because the file that holds it lives inside the folder it names. The program finds the data folder through the environment variable `JIDO_DATA_DIR` (11.7, 11.8, 11.10).
- Folder layout: the repository and the data folder, with their locations on the PC and on Unraid (11.10).
- Katakana: the checker treats a token written wholly in katakana as known, and a hand-edited file `avoid_words.txt` holds the exceptions (6.5, 6.6, 6.10, 11.7, 11.8, 14.2, 14.3). It also covers the never-use list of item 23.
- Extra-known words: a starting list of 55 words is drafted from the existing sentences and waits for Devonte's review (6.5, item 16).
- Open questions: item 23 is resolved, item 29 is reduced to the add-on dialogs and the subtitle import, and item 33 (Claude Code setup) is added (15).

## Changes in Draft 15

- Settings: `input_delimiter` (a new line by default) and `timezone` are added to `jido.toml`. The delimiter prompt is removed, and `continue_every` is confirmed as a setting. Leading and trailing whitespace on each token is ignored (4.1, 11.7).
- Entry order at the entry prompt is decided: common entries first, then entries where the typed form is the first-listed written form, then dictionary order (4.2, 14.1).
- Duplicate check: the same-run check is decided. The genanki GUID note is reworded to describe the CLI path (4.6).
- Extra-known words: a line without a reading accepts every reading of every matching JMdict entry (6.5).
- Statuses: the validation loop and its matching rules are marked Decided (6.6), timestamps as UTC Unix seconds are Decided (11.2), and the furigana rule of no fallback to other written forms is Decided (7).
- Wording: a note at the top of 3.2 on what the rebuild changes, the textbook-grammar ownership note (6.2), the Reading field for kana-only words (7), sentence audio repair by retyping the one word (8), the JMdict refresh cadence (4.5), template location (5.2), and the `generation_attempts` columns (11.2). Section 6.12 is condensed.
- Audio: the parked `<phoneme>` item becomes a test planned before the build (8, 15). A repaired expression audio file is saved through Anki's media API, and the card uses the file name that Anki returns, with a check in slice 9 (10, 14.3, 15).
- Section 13 carries status labels: CLI and subtitle import planned, browser extension possible, web app not planned.
- Section 15 gets a status tag on every item and a summary at the top. Item 32 is added (Anki collection backup).

## Changes in Draft 14

- Build process: the document is the reference, and each slice is cut into prompt-sized tasks in the chat with Devonte just before the slice starts. One task is one prompt to Claude Code, one reviewed result, and one commit. A branch holds one concept and reaches `main` through a pull request (2, 14.3, Appendix A).
- Tests: Claude Code writes them, and they are thorough. Devonte reads them and learns from them (2, 14.3, Appendix A).
- 14.3 gains a paragraph on why the slices are in this order and a list of working rules.
- Appendix A (`CLAUDE.md`): the opening, the finish check, the branch rule, and the testing line follow the process above.
- Open questions: item 15 is fully resolved, and item 30 is resolved with the repository plan: build in `jido-rebuild`, then swap the names (15).
- JMdict file: section 4.5 states the 2026-11-23 file (219,205 entries). The log header and the `jmdict_version` column record the version together with the dictDate, and the pinned extract is cut from that file (4.5, 11.2, 12.2, 12.3).

## Changes in Draft 13

- Decision-request payloads: resolve returns one decision at a time, the add-on resends its choices with each call, and the resolved object holds finished values as in the reference (4.4).
- Fields that stay the same between runs and fields that vary (5.4).
- Test doubles: saved Anthropic replies, a fake Azure client with saved mp3 files, and hand-run live tests (14.6).
- Deployment: one Docker image holding the server and the CLI, a mapped data folder, and a build on Unraid (11.8). The database runs in WAL mode (11.4).
- Backups and migrations: the Appdata Backup plugin covers the data folder, and migrations are numbered SQL files with a backup before each (11.9).
- A done-when list for each slice (14.3).
- Add-on: item 8 writes Audio only when the field is empty, item 6 is kept, the info function changes only the Notes field, and the menu layout stays open (10).
- `CLAUDE.md` is decided, with its text in Appendix A, and the code conventions in section 2 are extended.
- Open questions: item 15 is resolved except the brief for slice 1, and items 30 and 31 are added (15).

## Changes in Draft 12

- Add-on build order is decided: known-word sync, recolor, audio from the reading, sentence action, info function, browser button (10, 14.3).
- Add-on configuration layout is decided: server address, timeout, known-word decks, and a field mapping per note type (10, 6.5).
- The info function runs on a chosen deck or on the notes selected in the browser. Both note types have a Notes field (9, 10, item 5).
- Crash recovery: none. A crashed run is redone from the start (12.5).
- Open questions: items 22 and 24 are resolved, and item 29 (front ends) is added (15).

## Changes in Draft 11

- The add-on is a thin client of the Jido server. The server runs the lookup, checker, generation, audio, kanji blocks, and recoloring. The add-on shows dialogs and edits notes (10).
- The add-on talks to the server in two stateless calls, resolve and generate. Each word's generate call goes out as soon as its choices are made (4.4, 10, 11.5).
- The server is reachable on the home network only. The sentence about the Cloudflare Tunnel is removed, and the shared secret on the endpoints is lower priority (11.4, 11.5, 15).
- The sentence action has a list of checks. A blank Pitch Type counts as 0 and is written into the field, and a final Pitch Type of 0 clears the Pitch Accent field (10, item 8).
- Section 7 separates Kanjium's downstep number from the card's Pitch Type values (7).
- Cleaning of old notes moves out of the add-on into one-time Find and Replace passes. The Sentence-field brackets are cleaned (done) (10, items 2 and 4).
- The old-note conversion flow is confirmed for 352 notes (10, item 4).
- Known-word sync: the add-on sends the raw Reading, the server converts it, and the known rule reads the review log. Open item 4 is resolved (6.5, 10, item 3).
- Duplicate check: a free-text meaning on the existing note raises the prompt, and a note being regenerated is never its own duplicate (4.6).
- The deck-wide info function takes its data from the server (10, item 5).
- The recolor action is decided (10, item 7).
- One summary dialog before writing, with a modified-since-read check (10).
- One voice for every card (8).
- Open questions are updated (15).

## Changes in Draft 10

- The database has two tables, `known_words` and `generation_attempts`. The `settings` table and the `attempt_unknown_words` table are dropped (11.1, 11.2).
- `known_words` stores one `is_known` flag set by the add-on, with no state column and no known-since date (11.2).
- `generation_attempts` stores the unknown words as a JSON column, adds a `sentence_words` column for the recent-words window, and uses a `kept` flag in place of the accepted flag. There is no run ID (11.2, 6.5).
- Settings live in a hand-edited file, `jido.toml`, next to the other hand-edited files. Keys stay in `.env` (11.7).
- Duplicate check: the existing card's meaning is shown when expression and reading match, and a sense comparison applies only where the meaning is a JMdict sense (4.6).
- Open questions: the database discussion is resolved, and a discussion of the voice setting is added (15).

## Changes in Draft 9

- Words with no dictionary entry have no manual path. They go to the no-match list, and the add-on gets a sentence action for hand-made notes (4.3, 10, 15).
- Kana fallback: a kana word whose entry uses kanji is matched through a second index, with the entry prompt when several entries match (4.2, 14.1).
- Cleaning rules for the old Front fields are decided, with numbers from the export (10).
- Log layout is decided: a header with model and versions, a sentences line, a group for sentences kept with unknown words, and attempts, unknown words, and rescues in the detailed log (12.2, 12.3). Prompt-only mode is removed, and a run with no known words refuses to start (6.7, 14.3).
- Prompt v4 is accepted, with results from four runs (6.13, 14.5). The checker blanks the target with the noun ゲーム instead of 、, which fixed a false rejection of より (6.6).
- Generation time and worker count: measured times, the reference's pool of 5, and a worker-count setting with a default of 10 (6.14).
- Audio: a burst test passed 60 calls from 5 threads on one shared synthesizer. The documented free-tier limit of 20 calls per 60 seconds is not observed on this resource (8, 14.3).
- Open questions: the add-on discussion and the database discussion are added (15).

## Changes in Draft 8

- Saved choices are dropped, with the `expressions` and `meanings` tables and the reference's `/data` endpoints (11.1, 11.2, 11.5, 15).
- Suffix fallback is decided: a trailing な or する is stripped only when the typed word matches nothing, the stem must carry the matching part-of-speech code, and the card shows the stripped form (4.2, 5.1, 14.1).
- Allowed vocabulary for a sentence has four sources: known words, words from sentences accepted in the last N days (default 14), every word in the file being imported, and `extra_known_words.txt`. This replaces the rule that excluded the chapter's own words (6.5, 6.7, 6.8, 11.3).
- The known rule requires that Card 2 has ever reached review and is not suspended (6.5).
- Open questions: crash recovery and the window setting are added (15).

## Changes in Draft 7

- Grammar: the prompt reads one hand-edited file, `known_grammar.txt`, seeded once from the textbook files. The study route, the textbook catalog, the position setting, the import format, and JLPT mode are dropped (6.2, 6.3, 6.7, 14.3).
- Pitch color: the model always writes the type-0 color, and the code sets the final color after generation. The Pitch Formatting Number leaves the prompt and the user message (6.9, 6.13). A recolor action is proposed for the add-on (10).
- Meaning sent to generation: one chosen sense as a flat list joined by "; ", as in the reference. Prompt v4 is defined and untested (6.13).
- The Expression field shows what the user typed, with no exception for usually-kana words (4.2, 5.1). The doc's claim that the exception matched the reference is corrected (4.2, 8).
- Furigana is "not applicable" when the Expression on the card has no kanji (7).
- `extra_known_grammar.txt` is renamed `checker_stems.txt`, and its use is described (6.5, 6.6).
- Findings from a review of the reference code are recorded (3.3, 4.6, 8).
- Open questions are updated (15).

## Changes in Draft 6

- Model: `claude-sonnet-5-5` is decided for sentence generation (6.13). Its first-attempt pass rate on the vocabulary check was about 98%, against 67 to 71% for Haiku (14.5).
- Prompt: a rewrite (v3) is tested and adopted as the working prompt. It adds a vocabulary rule, a target-expression section, a highlight rule, and a translation rule (6.13). Findings from the test runs are recorded in 6.13.
- Meaning sent to generation: the sense chosen at the sense prompt (4.3). Testing used the first three senses of the JMdict entry (6.13).
- Checker rules: a target-in-span check against the written forms of the entry, phrase matching by reading, a grammar stems file, and other rules found in testing (6.6, 6.9).
- Extra-known files are renamed `extra_known_words.txt` and `extra_known_grammar.txt`. The words file format is decided, and the duplicate check ignores it (6.5).
- The prompt's known list carries expressions only, with no meanings (6.5, 6.8). The sense problem for known words stays open until it appears (15).
- Retry limit: 3 stays as a setting, with test evidence (6.6, 14.5).
- 14.5 is done, with results.
- Saved choices (11.1, job 3): proposed to drop.
- Open questions are updated (15).

## Changes in Draft 5

- Sentence cache: dropped (11.3). The `sentences` table is dropped. Saved choices (11.1, job 3) is open.
- Also-known file: a hand-edited list of known words that have no card. It joins the known set (6.5).
- Study-path vocabulary is removed from the sentence prompt. The prompt receives grammar only, and the fallback order becomes an empty-set guard (6.2, 6.7).
- Retry limit of 3 is accepted for now, as a setting (6.6).
- Checker matching rules found in testing are recorded (6.6, 14.2).
- Proxy test of the generation loop: 27 of 28 first attempts passed the vocabulary check (6.12). A pre-build test with Haiku is decided (14.5).
- Sentence audio: no tooling in Jido. The `<phoneme>` pitch spike is parked (8).
- Open questions are updated (15).

## Changes in Draft 4

- Multi-sense cards: a follow-up prompt asks which sense the sentence is generated from (4.3). This replaces the "first selected sense" proposal.
- Kanji meanings: the source is decided as the local KANJIDIC2 file, with a cap of 3 meanings, one kanji per line, placed after the part-of-speech line, and an optional override file (9). The character count in section 9 is corrected.
- Audio: expression audio stays as it is today, and a new add-on action repairs a mispronounced card from its Reading field (8, 10). An automatic alias rule and a persistent override list for expression audio are rejected.
- Open questions are updated (15).

## Changes in Draft 3

- Lookup source decided: a local JMdict-simplified file replaces the Jisho API for lookup (4.5). The file is refreshed monthly or less often, and tests use a small pinned extract.
- Matching rewritten (4.2). Every written form is indexed, senses are filtered by their restrictions, and an alternate form such as 登る resolves. This replaces Draft 2's "preserve behavior" decision.
- The card shows the word as typed, and furigana, pitch, and audio use that form (4.2, 7, 8). Pitch falls back to other written forms of the same entry (7).
- Skip and "enter my own meaning" choices at the reading and sense prompts (4.3).
- The import log is reorganized (12).
- A one-time parity test checks the new lookup against the existing deck (14.4).
- Sentence generation: the model keeps wrapping the target in a span, and the code checks only that a span exists. A gloss check on the highlighted span was considered and rejected. The prompt needs a major rewrite, and quality findings are recorded as examples (6.9, 6.11).
- Kanji meanings and a deck-wide add-on function are described, with the data source still open (9, 10).
- Azure TTS findings are recorded as open items (8).
- The license wording in 4.5 is corrected.
- Open questions are updated (15).

## Changes in Draft 2

- Scope is personal use by one user. Multi-user support is dropped, with no user ID columns and no per-user settings tables.
- The database stays SQLite. Its main job is the mirror of the Anki deck.
- Duplicate handling is decided (section 4.6).
- Known words come from two note types, Jido Model and Japanese vocab, in the main vocab deck. The Yomitan mining deck and the Animal Crossing deck are outside version one (section 6.5).
- Textbook lists follow a documented import format. A Claude-based import assistant is out of scope (section 6.2).
- Quartet Vol 1 covers chapters 1 to 6 and Vol 2 covers chapters 7 to 12. A third textbook is planned.
- The rebuild's module layout is chosen by Claude Code. The reference layout is documentation only.
- Old-note conversion flow, expression cleaning, and the add-on config mapping are described in section 10.

---

## 1. Purpose and scope

Jido generates Anki flashcards for Japanese vocabulary from a list of words. Each textbook chapter adds roughly 70 to 120 words, and each card has several elements. Making a chapter's cards by hand took about 6 hours. Jido produces them in under 10 minutes.

Goals of the rebuild:
- Rebuild Jido from scratch with Claude Code, one slice at a time, comparing each slice against the reference implementation and reviewing every diff.
- Add features that the current structure makes slow: kanji info on cards, multiple senses per card, duplicate detection, sentences built from words the user knows, deck sync through an Anki add-on, an installable CLI, and later text and subtitle import and a web app.
- Build for Devonte's own use. The app has one user.

Everything in this document is in scope for the rebuild. The build order follows slices (section 14).

## 2. Constraints and conventions

**Decided**
- Single user. No user ID columns, user tables, or multi-user hosting.
- No hard-coded study level. The grammar list is a file (section 6.2).
- No manual Anki re-export as the deck grows.
- Conventional methods are preferred. Interfaces and tables for later features go in from the start so later features do not force rewrites of earlier ones.
- Claude Code chooses the rebuild's module structure. The reference repository is read for behavior, and its layout is not carried over.
- Automation is the aim. The program reduces manual steps where data allows, for example a pitch lookup in a browser tab.

**Proposed**
- Place tables and interfaces early. Build features slice by slice.

**Code conventions**
- Python 3.12 or later, PEP 8, 79-character lines, relative imports within packages, descriptive variable names, code that reads and explains itself.
- Type hints on every function, PEP 257 docstrings, and comments within 72 characters. `ruff check`, `ruff format`, and `pytest` pass before a slice is finished.
- `main` is protected, and work reaches it through pull requests that pass CI, with one branch per concept. Commits are short imperative sentences. Branch prefixes `feature/`, `fix/`, `chore/`, `docs/`. The full text is Appendix A.
- Claude Code writes the tests, and they are thorough. Devonte reads them and learns from them.

---

## 3. Reference implementation (as-is)

This section documents the existing Jido so the rebuild can match its behavior. The module table describes the reference layout. The rebuild does not have to reproduce it.

### 3.1 Modules

| Module | Role |
|---|---|
| `cli.py` | Prompts (deck name, output name, study system and level), word loop, file import, resolve and generate orchestration, export |
| `jisho.py` | Jisho lookup and matching, reading and sense prompts, furigana lookup, part-of-speech labels |
| `pitch.py` | Kanjium lookup, manual downstep prompt, pitch type, SVG |
| `sentences.py` | Anthropic call, JSON parse, span check, one retry |
| `audio.py` | Azure TTS for expression and sentence audio, one retry each |
| `card.py` | Card object, genanki note creation |
| `session.py` | Session state, genanki model, study-level prompt assembly |
| `export.py` | `.apkg` output and import log |
| `api.py` | FastAPI and SQLite: GET, POST, PATCH on `/data` |
| `schema.sql` | Tables `expressions`, `meanings`, `sentences` |

### 3.2 Flow

This section describes the reference as it is. The rebuild differs in three places: no study-system prompts (6.2), a local JMdict lookup in place of Jisho (4.5), and a different database role (11).

1. Prompts: deck name, output name, study system (JLPT, Genki, Quartet) and level.
2. Word entry, one word at a time or from a file.
3. Resolve, on the main thread and interactive: Jisho lookup, reading choice, sense choice, database lookup, pitch accent (Kanjium or manual entry).
4. Generate, in a pool of 5 worker threads: furigana, sentence, expression audio, sentence audio, database insert (only when Jisho, sentence, and both audios succeeded), genanki note.
5. Export an `.apkg` file and a log.

### 3.3 Known limitations in the reference

- Pitch accent data is not fully accurate and can vary by meaning. No verification method exists.
- Generated sentences vary in quality (section 6.11).
- Expression audio is rarely mispronounced for kanji with several readings (about 10 of 2,316 notes).
- Jisho slug inconsistencies. The match compares the input only to the slug and never to the other written forms of an entry, so an alternate form fails with "no match found". Examples from the 2026-11-21 run: 登る (slug 上る), ご来光 (the entry's primary form is 御来光), and その他に. A kana-form slug such as 居なくなる may also fail when typed in kanji.
- The match never reads which written form a sense applies to. Jisho lists 8 senses for 上る, including "to be promoted", which applies only to 昇る.
- `except (json.JSONDecodeError, KeyError, Exception)` in `sentences.py` catches every exception without distinguishing causes.
- Duplicates are not detected.
- The Jisho API error path appends to `jido_session.card_failed`, a typo for `cards_failed`, so a Jisho API error raises `AttributeError`. The second lookup after stripping な or する is not guarded against the same error.
- The log calls every card with a step that did not complete a "partial failure", including cases that need no data (furigana for a katakana word) and manual pitch entries.

---

## 4. Input and resolution

### 4.1 Input contract (Decided)

A file is read whole and split on the delimiter set by `input_delimiter` in `jido.toml` (11.7), a new line by default. Each token is one word, called `user_input`: kanji, kana, or mixed. There is one column and nothing else. Blank tokens are skipped. Words can also be entered one at a time. The user is asked every `continue_every` words (default 25) whether to continue.

**Decided (Draft 15):** leading and trailing whitespace on each token is ignored, including a carriage return from Windows line endings, so a block of words copied from the log's no-match list can be pasted into a file and imported without cleanup.

### 4.2 Matching (Decided: local JMdict; replaces Draft 2's "preserve behavior")

The lookup runs on the local JMdict-simplified file (4.5). At startup the code builds an index from every `kanji[].text` and every `kana[].text` to the entries that contain it. A query is a lookup of the typed string in that index.

**Kanji or mixed input.** The typed string matches every entry that lists it as a written form, whether it is the primary form or an alternate. Typing 登る finds entry 1352570 (written forms 上る, 登る, 昇る; reading のぼる).

**Kana input.** Kana input is looked up in a second index, from every `kana[].text` to the entries that contain it. The typed kana matches an entry only when the entry has no kanji forms (for example ルート) or when a sense carries the `uk` tag. The file's tag table describes `uk` as "word usually written using kana alone". Kana input never matches an entry whose normal spelling uses kanji: such a word goes to the no-match list as typed, and the user types it with its kanji. Typing おいしい finds entry 1486650 (美味しい). Typing のぼる matches nothing, because that entry has no `uk` sense, so のぼる goes to the no-match list, and the user types 登る or 上る. For a usually-kana match, only the `uk` senses are listed (carried from the reference).

**Sense filtering.** A sense is listed when its `appliesToKanji` contains `*` or the typed form (for kana input, `appliesToKana`). Sense numbers keep the dictionary's numbering, so a filtered list can skip numbers.
- 登る: 1 sense (to ascend; to go up; to climb).
- 昇る: senses 2 and 4 (to ascend as a natural process; to be promoted).
- 上る: 7 senses in the のぼる entry (sense 4, "to be promoted", applies only to 昇る).

**Reading and sense restrictions (Decided 2026-11-30).** A reading applies to a typed kanji form when the reading's `appliesToKanji` contains `*` or the typed form. A reading with an empty list applies to no kanji form and is offered only for kana input. The reading prompt offers only the readings that apply to the typed form. After the reading is chosen, a sense is listed only when its `appliesToKana` contains `*` or the chosen reading. 今日 with きょう omits sense 2 ("these days"), which applies only to こんにち, and 明日 with あした omits sense 2 ("near future"), which applies only to あす. In the 2,387-note deck export, 23 of the 1,913 expressions that match a kanji form would be offered a reading that does not apply, and 32 would be offered a sense that does not apply to the chosen reading. The dictionary has 4,767 readings limited to listed written forms and 714 entries with kanji and a sense limited to some readings.

**Several entries.** A typed form can belong to several entries. 上る belongs to the のぼる entry and the あがる entry (id 1352290, 26 senses). The entry prompt lists each entry with its readings and written forms. **Decided:** katakana variant readings (アガる, オイシイ) are hidden. **Decided (Draft 15):** the entry prompt orders entries by three rules: common entries first, then entries where the typed form is the first-listed written form, then dictionary order. The order is display only. The user chooses the entry at the entry prompt (4.3) before generation, so generation never needs an automatic choice between entries. Example: 上る belongs to the あがる entry (written forms 上がる, 上る, 騰がる) and the のぼる entry (上る, 登る, 昇る). Both are common, and the のぼる entry is listed first because 上る is its first-listed form.

Each line of the entry prompt has the written forms, the readings in brackets, the first gloss, and a marker for common entries. Layout illustration for 上る, with placeholders for the glosses:

```
上る matches 2 entries:
  1. 上る, 登る, 昇る [のぼる]  <first gloss>  *common
  2. 上がる, 上る, 騰がる [あがる]  <first gloss>  *common
Choose 1-2, or skip:
```

**Suffix fallback (Decided).** The reference retries an input that ends in な or する without the suffix, and the rebuild keeps that behavior with one added check.
1. The typed string is looked up as typed.
2. When it matches nothing and ends in な or する, the suffix is removed and the stem is looked up.
3. A stem match counts only when the entry has the matching part-of-speech code on a listed sense: any `vs` code for する, `adj-na` for な. The reference accepts any stem match.
4. The card shows the stripped form (勉強する gives a card for 勉強), because the suffix is not part of the word the card teaches. The reference does the same, since it builds the card from the stripped string.
5. A word with no match, even after the fallback, goes to the no-match list as typed, with its suffix.

Devonte builds word lists by taking a textbook screenshot and having an LLM extract the expressions, so suffixes appear in his input. He enters adjective-na words without the な (友好的), and that form matches an entry directly.

**Typed form (Decided).** The Expression field shows the typed form for kanji input (any form the user typed) and for kana input that the first lookup matches (a kana-only entry or a `uk` sense). Typing おいしい gives a card that shows おいしい, typing 美味しい gives 美味しい, and typing ルート gives ルート. The one exception is a stripped する or な (the suffix fallback above). In the reference the Expression field is also the typed text, and only the pitch and audio lookups used the Jisho slug. Draft 3 considered an exception that shows the entry's first kanji form for kana input that the first lookup matches, and it is rejected. The first kanji form can be a rare spelling (ありがとう would show 有難う), the user could no longer produce a kana card for such a word, the new cards would differ in spelling from the older deck and could slip past the duplicate check, and audio from kana input is read more predictably. These reasons apply to usually-kana words, which the first lookup matches. Furigana, pitch, and audio all use the Expression on the card, which is the typed form except after a stripped suffix. Pitch has a fallback to the entry's other written forms (section 7). A usually-kana word typed in kana has no furigana, because the card has no kanji.

**Return shape (illustration).** For 登る: match type "alternate_form", entry id, typed form, readings, and a list of senses with their dictionary numbers, glosses, and part-of-speech codes.

### 4.3 Decision points (Decided)

1. **Entry and reading choice** when the typed form belongs to several entries or an entry has several readings (for example 開く: ひらく and あく). Each choice shows its readings.
2. **Sense choice.** Senses with part of speech "Wikipedia definition" are excluded (carried from the reference; check against JMdict-simplified data in slice 1). Senses are filtered as in 4.2.
3. **Duplicate prompt** after the sense choice, when the word matches an existing note (section 4.6).
4. **Pitch downstep (built)** when the four-step lookup in section 7 finds no row for the reading. The request carries the Expression on the card (4.2), the chosen reading, and the highest allowed number (the mora count of the reading). The answer is a whole number from 0 to that maximum, or skip. The prompt comes after the other choices (entry, reading, sense, duplicate), and a word skipped as a duplicate is not asked.
5. **Continue prompt** every `continue_every` words (default 25) in file import.

**Skip (Decided 2026-12-19).** The entry prompt, the reading prompt, and the sense prompt offer skip. The prompt layout is in section 13.1.
- A skipped word creates no card, and the log lists it under "Skipped" with the stage where it was skipped (section 12).
- A meaning the dictionary does not give is edited in Anki afterward, and the add-on's sentence action (section 10, item 8) regenerates the sentence from the edited Meaning.
- **Decided:** a word with no dictionary entry at all (世界文化遺産, 吉田ルート) has no manual path. The import never asks for a meaning or a reading for it. The word goes to the no-match list, and the add-on's sentence action (section 10, item 8) completes a hand-made note. Imports stay hands-off, because a file can hold many such words and a prompt for each would remove the time the tool saves. The skip choice above appears only at prompts that already exist for a matched word.

**Skipped pitch.** A skip at the pitch prompt makes the card with Pitch Type 0 and an empty Pitch Accent field, and the log marks the pitch step `–` (12.1). The skip is not stored, so the same word asks again on a later run.

### 4.4 Decision-request interface (Decided in principle)

The core never calls `input()`. It raises a decision request, and each front end answers it its own way: a CLI prompt, an Anki dialog, or a web form. Resolution runs one word at a time. Generation runs concurrently.

**Add-on route (Decided 2026-11-27).** The add-on answers decision requests through two stateless calls to the server (section 10). The resolve call returns the decisions one word needs, and the generate call carries the finished choices. The server keeps no session between them.

**Payloads (Decided 2026-11-28).** Resolution is sequential: the sense list depends on the entry, the duplicate check depends on the reading and the sense, and pitch depends on the reading. The server keeps no session, so the add-on sends the choices made so far with every resolve call, and the server returns the next decision or the finished resolution (illustration):

```
POST /resolve
{ "word": "上る",
  "choices": { "entry_id": 1352570 },
  "regenerating_note_id": null }

→ { "status": "needs_decision",
    "decision": { "kind": "sense",
                  "options": [ { "number": 1,
                                 "glosses": ["to ascend", "to go up", "to climb"] },
                               ... ],
                  "extras": ["skip", "back"] } }
```

The choices hold only what the user chose. At the entry, reading and sense decisions, the resolver takes a single option without asking and refuses a stored choice for that decision. Entry 1352570 offers one reading for 上る, so the choices carry no `reading`. The other two decisions are never taken automatically: `duplicate` is asked whenever an existing note matches, even when only one does, and `pitch` is always asked when the pitch data has no row for the word (Decided 2026-12-31).

The keys of the choices are `entry_id`, `reading`, `sense`, `duplicate`, `downstep` and `skipped_at`, and any other key is refused. A skip at the entry, reading, sense or duplicate decision is sent as `skipped_at` with the kind of that decision (`"skipped_at": "duplicate"`), and it ends the word with the status `skipped`. A skip at the pitch decision is sent as `"downstep": "skip"`, and `"skipped_at": "pitch"` is refused. Continue at the duplicate decision is sent as `"duplicate": "continue"`.

`extras` lists the answers a decision takes besides its options. `skip` is always there, `continue` only at the `duplicate` decision, and `back` at any decision once the choices hold at least one choice of the user. The sense prompt above offers `back` because the entry was chosen.

`status` is one of `needs_decision`, `resolved`, `no_match`, and `skipped`, and each carries one payload: `decision`, `resolved`, `word` (the word that matched nothing), and `stage` (the kind of the decision that was skipped). Examples are `{ "status": "no_match", "word": "吉田ルート" }` and `{ "status": "skipped", "stage": "duplicate" }`. `no_match` and `skipped` are normal results with HTTP status 200 (Decided 2026-12-31). The decision `kind` is one of `entry`, `reading`, `sense`, `duplicate`, and `pitch`. The fields of each option depend on the kind: an entry option has `entry_id`, `written_forms`, `readings`, `first_gloss` and `common`, a reading option has `reading`, a sense option has `number` and `glosses`, a duplicate option has `note_id`, `expression`, `reading`, `meaning` and `this_run`, and the one pitch option has `typed_form`, `reading` and `max_downstep`. The server always sends `this_run` as `false`, because it keeps no list of the words made in the current run (4.6, Decided 2026-12-31). A decision may also carry an optional `suggested` field that names the option the LLM picked. Only subtitle import fills it (13.2), and the CLI accepts it without asking, except for a word the LLM marked unsure, which arrives with no `suggested` value and gets the normal prompt. A front end that shows prompts may highlight the option. A front end that ignores the field behaves as before. `regenerating_note_id` carries the note under regeneration, so the duplicate check ignores it (4.6). The CLI runs the same loop in the same process.

**Raw word (Decided 2026-12-23).** The `/resolve` route converts the raw `word` with `jido.field_text.field_text` (5.1) once, before it calls the resolver, because only a stored field needs the conversion. The CLI's words, typed or imported, stay in the process, go straight to the core code, and skip the conversion. The resolver and `user_input` always see clean text. `/generate` receives the resolved object that `/resolve` returned, which is already converted, so it converts nothing and uses the `meaning` inside it as it is.

**Pitch choice.** The choices object carries `downstep`: the number entered at the pitch prompt, or `"skip"`. Unlike a skip at the other prompts, a pitch skip does not end the word (4.3).

**Invalid answers (Decided 2026-12-13).** An invalid answer at any prompt is asked again until the answer is valid or the user skips. No input at a prompt fails the word or the run. The driver asks again through the front end's rejection call. Choices that reach the core directly (for example from the add-on) raise an error, since a client should have validated them.

A `resolved` response carries the object that goes to the generate call (illustration). It holds only the values of `Resolved` (Decided 2026-12-31):

```
"resolved": {
  "user_input": "登る",
  "entry_id": 1352570,          "reading": "のぼる",
  "meaning": "to ascend; to go up; to climb",
  "sense_number": 1,            "manual_downstep": null
}
```

**Expression (Decided 2026-12-18).** `user_input` is the typed form that the lookup matched: the text as typed, or the stem when the suffix fallback stripped a する or な. It is the Expression on the card. Typing 勉強する gives 勉強, and typing 登る gives 登る. Generate uses `user_input` for the Expression field and for every step that works from the Expression.

`manual_downstep` is the number entered at the pitch prompt, an int, or null when the pitch was skipped or the prompt was not asked. A payload without the key reads as null. The pitch type, the pitch SVG, Notes, and the log steps belong to a separate CardData object and are not part of the object the add-on holds (Decided 2026-12-31).

The add-on holds the object between the two calls and sends it unchanged to generate, so generate receives the Expression in `user_input`. `/generate` rebuilds the card data from the object with `build_card_data`, which finds the dictionary entry by `entry_id`. It raises an error for an unknown entry, for a sense number or a reading that does not belong to the entry, and for a `manual_downstep` that is outside 0 to the mora count or that is given although the pitch data has a row for the word. The route answers such an error with 422. `user_input` and `meaning` are used as sent, and an empty value is accepted. A `manual_downstep` that passes is also used as sent (Decided 2026-12-31). The server never searches for the word again and never asks for the sense choice again (Decided 2026-12-23). Pitch is resolved before generation, as in the reference. In the CLI the object passes in memory, as in the reference.

**Generate response (Decided 2026-12-31).** `/generate` returns the finished card (illustration, with one of the five steps shown):

```
{ "fields": { "expression": "登る",
              "meaning": "to ascend; to go up; to climb",
              "reading": "登[のぼ]る",
              "sentence": "毎朝、近くの山に<span ...>登り</span>ます。",
              "sentence_meaning": "Every morning I <span ...>climb</span> ...",
              "pitch_accent": "<svg ...>",   "pitch_type": "1",
              "audio": "[sound:jido-....mp3]",
              "sentence_audio": "[sound:jido-....mp3]",
              "notes": "<div class=\"jido-pos\" ...>...</div>..." },
  "audio": [ { "file_name": "jido-....mp3", "base64": "..." }, ... ],
  "steps": [ { "name": "Sentence generation", "mark": "✓", "wording": "",
               "group": null, "summary": "" }, ... ] }
```

- `fields` holds the ten fields of the export card (5.1), keyed by the role names of the add-on config (10). Every value is a string, `pitch_type` included. The kanji block is part of the Notes field.
- `audio` holds one object for each audio file of the card, read from the card's audio paths. A card with no audio gives an empty list.
- `steps` holds the step records of the run log (12.3) in their log order: furigana, pitch accent, sentence generation, expression audio, sentence audio. `group` is the summary group that lists the step (12.2), or null. Each step carries its mark, wording, group and summary. The lines under a step (attempts, rejections, phrase rescues) belong to the detailed log of the CLI (12.3) and are not in the response (Decided 2027-01-01).

| What happens | Status | Response |
|---|---|---|
| An API error or an unusable reply (`invalid_json`, `missing_field`) | 200 | When no earlier attempt is kept: empty sentence fields and a ✗ sentence step in the `no sentence` group. The sentence audio is not made, so its field is empty and its step has the mark –. When an earlier attempt is kept: the card has that attempt's sentence, with a ✗ step in the group of the kept attempt (6.6 step 5, Decided 2027-01-01). |
| A failed audio call | 200 | That audio field is empty, with a ✗ step in the `audio failed` group |
| A missing span (`no_span`) | 200 | The sentence is kept, with a ✗ step in the `highlight problem` group |
| A sentence kept with unknown words after the retries ran out (6.6, Decided 2027-01-01) | 200 | The card has the kept sentence, with a ✗ step in the `sentence has unknown words` group |
| The deck has no known word (6.7, Decided 2027-01-02) | 422 | A string `detail` that tells the user to sync the known words first. No card is made. From slice 9 the sentence action and the sentence check refuse with the same status and `detail`. |
| Any other exception | 500 | No card for this word. The other words continue. |

The add-on counts a note's sentence step as failed when `sentence` or `sentence_audio` is empty, because Sentence, Sentence Meaning and Sentence Audio are written together or not at all, and the old values stay (10). The browser button still writes the other fields of the response, Pitch Type and Pitch Accent included (10, item 1). The expression audio is separate: an empty `audio` field leaves the note's Audio field as it was and does not fail the sentence step (Decided 2026-12-31). The mark ✗ is not the sign of a failed sentence step, because a highlight problem and a sentence kept with unknown words also have it, and their sentences are still written.

### 4.5 Lookup source (Decided: local JMdict-simplified)

The lookup uses the JMdict-simplified JSON release (scriptin/jmdict-simplified), replacing the unofficial Jisho API for lookup. This replaces `fetch_word` (about 220 lines that rebuild written forms, readings, and the usually-kana tag from Jisho JSON) with a lookup over structured data, and removes the dependence on an unofficial service.

**File (checked 2026-11-28).** The file Devonte uploaded is release 3.6.2 with dictDate 2026-11-23 and has 219,205 entries. The English JSON is about 118 MB (11.5 MB zipped). An earlier download labeled 3.6.2 has dictDate 2026-10-26 and 218,963 entries, so the version number alone does not identify a file.

**Schema (checked against the file).** A word has `id`, `kanji[]` (`common`, `text`, `tags`), `kana[]` (`common`, `text`, `tags`, `appliesToKanji`), and `sense[]`. A sense has `partOfSpeech` (codes, never empty), `appliesToKanji`, `appliesToKana` (`*` means all), `related`, `antonym`, `field`, `dialect`, `misc` (holds `uk`), `info`, `languageSource`, and `gloss[]` (`lang`, `gender`, `type`, `text`). The top level has `version`, `languages`, `commonOnly`, `dictDate`, `dictRevisions`, and `tags` (a code-to-description table).

**Update routine (Decided).** The file is refreshed when Devonte chooses, a few times a year at most. The JMdict version and dictDate are recorded in the generation log. Tests run against a small pinned extract cut from the 2026-11-23 file, so a refresh never changes a test result.

**License.** JMdict derivatives, including this file, fall under the EDRDG license, and attribution is required (section 16). Kanjidic derivatives are CC BY-SA 4.0.

**JLPT and similar tags.** Jisho shows JLPT and WaniKani tags, and the JMdict-simplified file does not carry them. A JLPT field would come from another data source through the deck-wide info function (section 10).

### 4.6 Duplicate handling (Decided)

- **When.** The check runs after the reading choice and the sense choice, before the pitch prompt and before any Anthropic or Azure call, so a duplicate costs no API usage.
- **Identity.** A duplicate has the same expression, the same reading, and the same sense, with the existing note's Expression and Meaning read as field text (5.1). A different reading or a different sense is a new card, never a duplicate (for example 開く as ひらく and as あく). The sense comparison works where the existing note's Meaning is a JMdict sense (notes made by Jido and old notes after conversion). The check reads a stored Meaning as a whole, and it counts as a JMdict sense only when it equals the text of a sense, its glosses joined by `; ` (Decided 2026-12-19). For a note whose Meaning is free text, a match on expression and reading raises the prompt with that note's meaning shown, and Devonte decides. Old notes that were never converted can slip past the check, and that is accepted.
- **Action.** On a match, the prompt shows the existing card's meaning and offers skip or continue. The default is skip.
- **Batches.** Nothing is skipped silently. Each duplicate in a file import raises the same prompt.
- **Checked against.** The deck mirror in the database (section 11), which holds every note of the configured note types in any state. Until the first sync from the add-on, the rows of the import script hold every note of the export (6.7, Decided 2027-01-02). **Decided (Draft 15):** in the CLI, also the words earlier in the same run, so a word that appears twice in one file raises the duplicate prompt the second time. The server has no same-run check and keeps no list of the words made in the current run, because the add-on works on notes that are already in the deck mirror (Decided 2026-12-31). The notes of the old-note conversion reach the mirror at the sync after their regeneration (10, item 4, Decided 2027-01-01). Notes added in Anki since the last sync are not in the mirror, and "Sync known words now" (10, item 3) refreshes it.
- **Free-text meanings and regeneration (Decided 2026-11-27).** When the existing note's Meaning (its field text, 5.1) is free text, the check cannot tell whether it is the same sense, so an expression and reading match always raises the prompt, with the existing meaning shown and skip as the default. When a JMdict-sense meaning differs from the sense chosen, no prompt appears and a second card is created. A note being regenerated is never counted as its own duplicate: the check compares notes by `note_id` and ignores the note under regeneration. A note whose Reading is empty in the mirror, as an old note is before its first regeneration, does not match a chosen reading and is not found as a duplicate. Two old notes that share an Expression are therefore both regenerated. This is accepted, because the old notes are regenerated once and then have a Reading (Decided 2027-01-01).
- **Script of the Expression (Decided 2026-12-18).** The check compares Expression text, so a deck note that stores a word in kana and a list that writes it in kanji (そこ and 底), or the reverse, are not matched, and this is accepted.
- **Second sense (Decided 2026-12-19).** A second sense of a word is a second card, and each card gets its own sentence. An "add a new sense to the existing card" action is not planned.
- **genanki GUIDs.** genanki derives the default note GUID from all fields. A word run again through the CLI therefore imports into Anki as a new note, not an update, because its sentence differs. Regeneration in the add-on edits notes in place and is not affected. This check is the guard against repeats.

---

## 5. Card data

### 5.1 Note type "Jido Model"

| Field | Content | Source |
|---|---|---|
| Expression | `user_input` (4.4): the word as typed, minus a stripped する or な | User, JMdict |
| Meaning | The glosses of the chosen sense joined by `; ` | JMdict |
| Reading | Reading with furigana after each kanji, for example `漢[かん]字[じ]`, segments separated by spaces | JmdictFurigana, plain kana when no data |
| Sentence | Japanese sentence with the target in a colored span | Claude |
| Sentence Meaning | English translation with the target in a colored span | Claude |
| Pitch Accent | Inline SVG | Generated from Kanjium or manual entry |
| Pitch Type | 0 unknown or skipped, 1 heiban, 2 atamadaka, 3 nakadaka, 4 odaka | Derived |
| Audio | `[sound:...]` for the expression | Azure TTS |
| Sentence Audio | `[sound:...]` for the sentence, HTML tags stripped and HTML entities unescaped before synthesis (8) | Azure TTS |
| Notes | Part-of-speech labels in Japanese joined by `／` (for example 一段動詞／他動詞), then the kanji info block (section 9) | JMdict, KANJIDIC2 |

Color by pitch type: 0 `rgb(177, 156, 217)`, 1 `rgb(141, 211, 111)`, 2 `rgb(255, 105, 97)`, 3 `rgb(111, 168, 220)`, 4 `rgb(255, 179, 71)`.

The genanki model ID is 1098463829.

**HTML escaping (Decided 2026-11-30).** Anki fields hold HTML. Text that comes from outside the model is HTML-escaped before it goes into a field: JMdict glosses (62 contain `&`, such as R&D, and 3 contain `<` or `>`), and a subtitle line (13.2). A subtitle line also has its formatting codes (SRT `<i>` tags, ASS `{\an8}` codes) removed first. The model's sentences get no validation beyond the span check of 6.9, because hundreds of cards have produced no malformed HTML. A malformed card found later gets a failing test first (Appendix A).

**Expression and Meaning escaping (Decided 2026-12-13).** The Expression and the Meaning fields are HTML-escaped for `&`, `<`, and `>`. Quote marks stay as typed, since they need no escaping between tags. No JMdict written form contains `&`, `<`, `>`, or a quote mark (measured over 500,216 forms), so ordinary cards are unchanged. The lookups use the raw typed text.

**Field text (Decided 2026-12-13).** The field text of a stored field is its content with each HTML tag replaced by one space, HTML entities unescaped, every run of whitespace (non-breaking spaces included) collapsed to one space, and the ends trimmed. `勉強&nbsp;` gives `勉強`. Every comparison with a stored Expression or Meaning, and every use of one, works on its field text. The Reading field keeps its own rule, the reading conversion in 6.5, and the Sentence field keeps its own rule (10, item 9). The function is `field_text` in `src/jido/field_text.py`, and it is called once, on the raw stored field. The server calls it at the entry of each route that takes a stored Expression or Meaning (11.5). The sync is one of them (10, item 3), so `known_words` holds the Expression and the Meaning as field text (11.2). The duplicate check (`src/jido/resolution/duplicates.py`) compares that text as given and unescapes nothing: the Expression comparison is exact, and the Meaning comparison trims the ends (Decided 2026-12-23, slice 6a).

**Notes field (Decided 2026-12-13).** The Notes field holds up to two blocks: the part-of-speech line, `<div class="jido-pos" style="margin-bottom:0.6em">…</div>`, followed by the kanji block (section 9). A block that has no content is left out, and Notes is empty when both are empty. Every block in Notes carries a 0.6em bottom margin as an inline style, so a block spaces itself from the content below it. The subtitle-import source line (13.2) becomes a `div` with class `jido-source` and the same style.

### 5.2 Card templates

- **Card 1 (recognition).** The front shows the Reading field without furigana, with a "Show reading" button that reveals furigana. The back shows expression, reading, pitch diagram, meaning, sentence, sentence meaning, notes, and both audios. The practice goal is to recognize the expression without furigana.
- **Card 2 (audio).** The front plays the expression audio, a silence file, and the sentence audio. The back shows expression, reading, pitch, meaning, sentence, sentence meaning, and notes. The practice goal is to recognize the word by ear and draw its kanji.

In the reference, templates and CSS live in `data/templates/` (`card1_front.html`, `card1_back.html`, `card2_front.html`, `card2_back.html`, `model_css.txt`). A sample card is in `assets/sample_card.png`. The rebuild's repository layout is settled at slice 1. The templates ship with the code, and only user data lives in the mapped data folder (11.8).

**Template files (Decided 2026-12-22).**
- The templates are named "Card 1" and "Card 2". The files are `card1_front.html`, `card1_back.html`, `card2_front.html`, `card2_back.html` and `model_css.txt` in `src/jido/templates/`. The four template files are byte-for-byte copies of the reference at commit 65acd37.
- `model_css.txt` differs from the reference by removed rules that no template uses: both `.screenshot img` blocks (the file held the block twice), four unused custom properties (`--muted-light`, `--dim-light`, `--accent-light`, `--accent-dark`), two selectors that a broader selector in the same rule covers (`.nightMode .pitch svg.pitch` and `.pitch svg.pitch` inside the `@media` block; both rules set the same filter, and the winner is the same for every element), and a commented-out `.expression::after` underline rule (Decided 2026-12-22, 15, item 42).
- `load_template_text(file_name)` in `jido.export.template_files` reads a file through `importlib.resources` as UTF-8, with no stripping. A missing file raises `FileNotFoundError`, with no fallback to a built-in default.
- Card 1's front uses `kanji:Reading` and `furigana:Reading`, and both backs use `furigana:Reading`. The templates keep the `furigana:` filters on Expression, Sentence and Notes, because Notes of older cards still hold furigana brackets and the filter does nothing to text without brackets. New cards carry furigana only in the Reading field. Every field name in the templates is one of the ten of 5.1.
- Card 2's front plays `_silence.mp3`, the only media name in the templates. The file lives in the Anki media folder of Devonte's collection, the export does not ship it, and Anki's Check Media ignores media names that start with an underscore.

### 5.3 Note type changes

Anki matches note types by ID on import. Forum reports say existing notes cannot update when a note type's fields have changed, and a name clash creates a suffixed duplicate note type. The genanki model has a fixed ID. Adding a field through `.apkg` import risks either result. For this reason kanji info goes inside Notes (section 9). **Open:** a separate field added in place by the add-on later (the Anki Python API has `models.add_field`).

**Import and identity (Decided 2026-12-22).**
- The note type keeps the ID 1098463829, the name "Jido Model", the ten field names in the order of 5.1 and the two template names.
- Anki matches note types by ID on import. Anki's documentation says it adds characters to a name to avoid merging or overwriting an existing note type, and forum reports say an imported note type whose name matches an existing note type with a different ID gets a "+" appended. Existing cards update only when the name, number and order of fields and templates are unchanged (Anki manual, "Some updates were ignored because the note type has changed"). With the ID and name fixed, an import creates no second note type.
- The import dialog's "Update notetypes" option (If newer, Always, Never) decides whether an existing note type takes the package's template and CSS text. genanki 0.13.1 writes the `timestamp` argument of `write_to_file`, which defaults to the export time, as the note type's modification time ("mod") on every write. The package's note type therefore always counts as newer, so the default "If newer" replaces the live templates and CSS on every import. Devonte sets the option to Never (Decided 2026-12-22).
- The deck ID is `int(hashlib.sha1(deck_name.encode()).hexdigest(), 16) % (1 << 31)`, as in the reference, so the same deck name gives the same deck.
- The genanki note GUID stays at genanki's default (4.6).
- A package built with the cleaned CSS (5.2), imported over the existing Jido Model, replaced its CSS and created no second note type (15, item 42). Run by hand 2026-12-22. In the debug console of Devonte's collection, the live Jido Model's CSS and four templates equal the repository files.
- genanki 0.13.1 leaves its temporary collection file after every export, successful or not, so each export leaves one small file in the container's `/tmp` (14.3).

### 5.4 Fields that stay the same between runs (Decided 2026-11-28)

| Fixed for a given word | Varies on every run |
|---|---|
| Expression, Meaning, Reading (with furigana), Notes and the kanji block, Pitch Accent, Pitch Type, Audio (the expression recording) | Sentence, Sentence Meaning, Sentence Audio |

The fixed fields follow from choices the user makes (Expression, Meaning, Reading) or from the Expression itself (Notes, the kanji block, pitch, expression audio). The varying fields come from the model, which writes a new sentence on each run. A rerun writes the expression audio under the same hash name and overwrites the earlier file (12.5).

Two later changes can alter a fixed field on an existing card: an edit to the kanji override file, and a JMdict refresh. The info function reruns the kanji block (10, item 5). A card's Meaning is text copied when the card was made, so a JMdict refresh changes only cards made afterward, unless the browser button reruns the card (10, item 1).

Tests (14.6) check the fixed fields for exact values. For the varying fields they check conditions: a span in both sentences and a passing vocabulary check.

---

## 6. Sentence generation

### 6.1 Reference behavior

- Model `claude-haiku-4-5-20251001`, `max_tokens` 1000.
- System prompt is `data/system_prompt.txt` plus the study-level text, prompt-cached.
- The user message is `Expression: <typed word>; Meaning: <glosses of the selected sense joined by "; ">; Pitch Formatting Number: <0-4>`. The model receives the glosses of the one selected sense and chooses among them.
- The response is JSON with `japanese` and `english`. The call succeeds when both contain `<span`. The check looks only for the presence of a span. One retry on failure (two attempts in total).
- Prompt sections: grammar and vocabulary scope, output format, sentence requirements (including a cap of one subordinate or embedded clause structure), language, pitch formatting.
- Study context for Genki and Quartet: the last 5 chapters of the chosen textbook, chapters `max(1, N-4)` through N, with vocab and grammar in the same file. JLPT mode passes only the level.
- Observed issues: the prompt says the combined vocabulary and grammar list is closed, but every bullet defines grammar scope, so no vocabulary rule is stated outright. Sentences used words the user did not know. Named people from vocab lists appeared in unrelated sentences (fixed by removing names from Quartet chapter 1 vocab).

### 6.2 Grammar file (Decided)

The prompt receives the grammar points Devonte knows from one hand-edited text file, `known_grammar.txt`. It has one point per line in the format of the textbook entries (for example `～てから (after doing)`). Lines that start with `#` are comments and are not sent. When he learns a new point, from Quartet or from anywhere else, he adds a line.

The app has no study-level prompt, no study position setting, no textbook catalog, and no textbook import format. The reference's JLPT mode and study-system prompt are dropped, since the app has one user. A study source other than textbooks later means editing the file.

**Seeding.** `seed_known_grammar.py` runs once. It copies the `Grammar:` lines of Genki 1 to 23 and Quartet 1 to 3 from the textbook files in `data/levels/` into `known_grammar.txt` (179 points). After that the app does not read the textbook files, and their `Vocabulary:` sections are unused. The sentence prompt never receives textbook vocabulary, because the known set from the deck and `extra_known_words.txt` supply the vocabulary (6.5). The seed script copies the grammar lines unchanged, so the 179 lines hold 178 distinct points: `～ましょう (let's...)` appears twice. Nine other points, such as `～から` and `～ている`, appear on two lines with different glosses. For `～のに` and `～ことにする`, one of the two lines has no gloss. The loader ignores a leading byte order mark. After seeding, Devonte edits the file by hand.

**Upkeep.** A point missing from the file only restricts the model, which is the safe direction, and the checker gives no signal. Before generating a chapter's words, add that chapter's grammar points, then restart the container, because the grammar list is read at start (11.10).

**Ownership.** `known_grammar.txt` is Devonte's own list. It was seeded once from the textbook grammar lists and grows by hand. It is not committed to the repository (Appendix A).

### 6.3 Grammar size (Decided)

The prompt sends the whole file. With Genki 1 to 23 and Quartet 1 to 3 the seeded file has 179 points. The model tests so far sent grammar through Quartet 9, 11, and 12 (about 266 entries and 6,500 characters), which is a larger list than the file holds. The v4 test round used the file (6.13).

### 6.4 Vocabulary scope (Decided goal)

A sentence uses only words the user knows, plus the target word, particles, and similar function words.

### 6.5 Known words (Decided)

**Source.** Version one reads known words from the user's Anki deck through the add-on (section 10), restricted to two note types in the main vocab deck: Jido Model and Japanese vocab. The two have the same structure. The CLI reads the known set from the database, which reflects the last desktop sync. Until the first sync from the add-on, the rows of the import script hold every note of the export (6.7, Decided 2027-01-02).

**Outside version one.**
- The Yomitan mining deck. Its note structure differs too much from the Jido structure. Words known only from mining count as unknown to the checker. That causes occasional extra retries, and the fewest-unknown fallback (section 6.6) handles the result. The mining deck can return as its own config entry once it grows or once its structure is mapped.
- The Animal Crossing deck. Devonte has not reviewed it for months. It can be added to the deck list later.
- Setup screens and mappings for other people's note types.

**Config mapping.** A lookup in the add-on config (Tools → Add-ons → Config) maps a note type name to its word field, its reading field, and the rule for the deciding card. Preconfigured entries:
- `Jido Model`: Expression, Reading, Card 2.
- `Japanese vocab`: Expression, Reading, Card 2.

The deck list in the same config holds the main vocab deck. Adding a deck or note type later means one config entry. A later entry may omit the meaning field. Actions address fields by name and leave every other field untouched. One of Devonte's notes has a Screenshot field that is not part of 5.1, so a position-based mapping would break. The config therefore names the fields each action reads or writes, per note type. The layout is in section 10.

**Definition.** A note is known when its Card 2 has ever reached review and is not suspended. Card 2 decides because the sentences are heard. A card in relearning counts as known.

**Resets and suspended cards (Decided, verified 2026-11-27).** Both cards are reset when a kanji is studied formally, and the word stays known because the rule counts a word whose Card 2 ever reached review, using Anki's review history. The add-on applies the rule, since it has access to the review history. A suspended Card 2 excludes the word. A word that keeps causing problems is suspended and left until Devonte is ready for it, with no reset to new. Unsuspending returns the word to the known set. **Verified** on 2026-11-27: Devonte resets with Reset in the browser, with "Restore original position" and "Reset repetition and lapse counts" ticked, and Card Info on a reset card still lists all earlier reviews. The rule therefore reads the review log. Card 2 counts as having ever reached review when its log has a row of type review or relearn, or a row with a positive interval, and its queue is not suspended (a buried card still counts). The sync build tests the assumption that graduation from learning is logged with a positive interval, by comparing the rule's count with Devonte's own sense of the deck (15, item 28).

**Entry contents.** Expression, reading, and meaning are stored. **Decided for now:** the prompt's known list carries the expression only, and the checker matches by the match rule below, on the expression (the field text of the stored Expression, 5.1) and, for words written in kana, on the reading. A sentence can therefore use a sense of a known word that Devonte has not learned, and the checker cannot detect it. This stays as a risk until it becomes a problem (15, item 18).

**Match rule (Decided 2027-01-01).** A word of the sentence is known when its written form equals the written form of a deck word. The written form of a sentence word is its lemma after the hyphen cut (6.6), its surface, or its orthographic base. When the sentence word is written wholly in kana, its reading is also compared with the reading of each deck word. A kanji lemma also matches a deck word written in kana through the reading (居る and いる, 6.6). In this word-by-word matching, two kanji spellings never match through a shared reading. A deck word 開く is accepted for both ひらく and あく. A deck word 機会 does not make 機械 known, although both are read きかい. An empty reading never matches. This holds for a deck word with an empty reading and for a sentence word whose reading is empty, so two empty readings are not equal (Decided 2027-01-02).
- **Evidence (measured 2027-01-01).** The rules were compared on 2,080 deck sentences with the real tokenizer and with every note counted as known. The any-form rule of the prototype (`data/temp/haiku_test_v4.py`, not in git), which accepts a match on any written form or reading, passed 1,561. This rule passed 1,543, and 1,513 without the part that matches a kanji lemma to a deck word written in kana. A rule that required written form and reading together passed 1,405. All four runs skipped every token that UniDic tags as a suffix, counters such as 本 and 枚 included, as the prototype does.

**Reading conversion.** The Reading field holds furigana in bracket format. The add-on sends the field as it is, and the server converts each reading to plain kana (one function, `reading_to_kana`, for the sync, the sentence action, audio from the reading, and the sentence check, each at its own route entry (11.5), and for any import of old data), because the checker compares against the kana reading that UniDic returns. Each base and its bracket become the bracket contents, kana outside brackets stays, and the separating spaces are removed. 食[た]べる becomes たべる. The converted reading is stored with the expression and is also what the duplicate check compares. The checker compares readings in hiragana. UniDic returns readings in katakana, and the tokenizer wrapper converts them to hiragana. The vocabulary builder converts the stored reading to hiragana when it builds the lists, so a reading written in katakana (ルート) matches the same way. The stored reading stays unchanged, because the duplicate check matches it exactly (Decided 2027-01-01). Kana in the sentence action's reading check (10, item 8) means hiragana, katakana, and ー.
- **Base (Decided 2026-12-13, Rule B).** The base of a bracket is the run of characters before `[` that contains no whitespace and no bracket. A base therefore begins after the last space, the last `]`, or the start of the text, and kana before a kanji needs a space to stay out of the base (お 風呂[ふろ]).
- **Tags (Decided 2026-12-13).** An HTML tag becomes one space, entities are unescaped, and all whitespace is removed. `食[た]べ<br>物[もの]` gives たべもの, because the tag is treated as a space. Deleting the tag instead would give たもの. Anki's furigana filter also ends a base at a tag (its pattern ` ?([^ >]+?)\[(.+?)\]` stops at `>`), so `<b>お</b>風呂[ふろ]` keeps お in Anki and in the conversion.
- **Kana script (Decided 2026-12-13).** Kana outside the brackets keeps the script it was written in: ルート stays ルート, and ゴミ箱 gives ゴミばこ. The sync stores the reading in that script and compares nothing (10, item 3).

**Cleaning of deck entries (Decided 2027-01-02).** The vocabulary builder cleans a stored expression before it uses it for matching. It removes the tildes ～ (U+FF5E) and 〜 (U+301C), brackets with their contents, whitespace of every kind, and the marks 。、！？ with their ASCII forms (. , ! ?). In the current export the expressions contain only ～ (U+FF5E), in 18 notes, and 〜 (U+301C) occurs in readings. The stored value stays unchanged. The builder does not clean stored readings. It uses them as stored after the hiragana conversion, and a reading with extra marks (for example じん；〜にん) matches no kana word of a sentence (Decided 2027-01-01).

**Known-word and checker files (Decided).** Three hand-edited text files. Each one is optional, and a missing file counts as an empty list. The server reads them at startup, after the grammar list, and an edit takes effect after the container restarts (11.10). An empty list stops nothing, unlike an empty grammar list, which raises `StartupError` (14.3) (Decided 2027-01-01).
- `extra_known_words.txt`: words Devonte knows that have no card in the deck (山, 川, 街 are examples). One word per line, with an optional reading after a tab, so a word written in kana in a sentence (やま) matches its kanji form (山). Lines that start with `#` are comments. The checker needs no definitions. The file merges into the known set before the prompt's known list is built and before the checker runs, so the model may use these words and the checker accepts them. It starts with a list of 41 words, taken from the existing sentences (words used three or more times without a card, minus katakana words and name fragments) and reviewed by Devonte, and it grows as sentences are checked and from the unknown words that the log reports (15, item 16). **Decided (Draft 15):** a line with a reading uses only that reading. A line without one accepts every reading of every JMdict entry that has that written form (for example 山 accepts やま, さん, ざん and むれ, and 今日 accepts きょう, こんにち, こんち and こんじつ).
- `checker_stems.txt`: grammar stems that UniDic splits into pieces that look like unknown words (かもしれ, from かもしれない, where しれ resolves to the verb 知れる). The checker replaces each listed stem with 、 before it tokenizes (Decided 2027-01-01). The model never sees this file, and it is separate from `known_grammar.txt` (6.2), which is the list sent to the model. A line is added when a rejected sentence names an unknown word that is a piece of a grammar pattern Devonte knows. The log lists the unknown words for every rejected attempt. The line is the text as it appears in the sentence, one stem per line, with `#` for comments. Entries are whole stems. A short fragment (しれ) would also delete the real word from every sentence and hide genuinely unknown words. A word Devonte knows as vocabulary goes into `extra_known_words.txt`.
- `avoid_words.txt` (Decided 2026-11-29): words that a sentence must not use. One word per line, with `#` for comments. The checker rejects a sentence that contains a listed word, even when the word is otherwise known (it has a card, it is in `extra_known_words.txt`, or it is written in katakana), and names it among the unknown words. **Decided 2026-11-30:** the target word of the card is exempt. Without the exemption, a card whose target is on the list would fail every attempt, because the sentence has to contain the target, and it would end up flagged with unknown words each time. A word is added when it shows up on a card, for example カンニング, which means cheating on a test.

**Katakana words (Decided 2026-11-29).** The checker treats a token written wholly in katakana as known, and the prompt gets one line that allows katakana loanwords (6.10).
- **Why.** In the 2,003 sentences of the export, 100 of the 518 distinct words with no card are katakana, and they account for 146 of the 830 uses (18%). Most are everyday loanwords (タバコ, バター, チーズ, タクシー, パスポート, エレベーター) that sound close to their English source and are easy to understand by ear. Listing each one in `extra_known_words.txt` would add 100 or more lines for this sample alone.
- **Exceptions.** The `wasei` flag in JMdict-simplified cannot separate misleading words from ordinary loanwords. カンニング and マンション both carry `wasei: false`, and 32,134 of the 37,821 katakana-only entries have no language-source data at all. Exceptions therefore go in `avoid_words.txt`.
- **Side effects.** Katakana-written Japanese words (ダメ, コツ) and onomatopoeia (ワクワク) also pass. A misleading word shows up on a card before it is listed. Devonte adds it to the file and regenerates the card with the sentence action (10, item 8).

**Decided:** the duplicate check (4.6) reads the deck mirror only, so a word in the words file can still get a card. Devonte may make cards for words he already knows.

**Export findings.** The export Devonte supplied (2,387 notes) yields 4,266 known forms and 2,354 distinct expressions after cleaning. 354 notes have an empty Reading field. The import script (6.7) takes the reading from the Reading field only, with no fallback to a kana column, so those notes have an empty reading and match by written form only, because an empty reading never matches (match rule above, Decided 2027-01-02). The export includes words from the most recent chapters (登山, 富士山, 付録), so it covers either the whole deck or cards that have not graduated. The list sent to the model must come from cards that meet the known rule above, and the add-on applies that rule.

**Allowed vocabulary for a sentence (Decided).** A sentence may use words from four sources:
1. Known words from the deck (the definition above).
2. Recent words: the target words of the cards generated within the last N days, read from the `word` and `reading` columns of the kept rows in the generation log (11.2). Every created card contributes its target word, including a card whose sentence kept unknown words and a card with no sentence. No word from inside a sentence enters the window, so a word that appeared in a sentence without a card of its own never does. The window reads each expression and reading pair once, so a card generated several times, which has several kept rows, adds one entry to the allowed vocabulary. N is the setting `window_days` (11.7), with a default of 14. N of 0 turns tiers 2 and 3 off and gives strict mode.
3. Every word in the file being imported, including a word that later fails lookup. Resolution and generation overlap (4.4), so the app cannot know at the start which words will fail. The vocabulary builder takes these words as a parameter. `/generate` has no field for them, so the add-on's calls send none and this source is empty there. The slice 8 CLI passes the words of its import file (Decided 2027-01-01).
4. `extra_known_words.txt`.

In the prompt, sources 1 and 4 go in the cached system block, and tiers 2 and 3 go in a second system block after the cache marker (6.8, Decided 2026-12-31).

Tiers 2 and 3 let related words from one chapter support each other's sentences (a mountain-climbing chapter gets mountain-climbing sentences), and they cover a word added alone a few days after its batch. Devonte learns a chapter's words together, so a sentence that uses a related new word adds context. His cycle is the chapter's vocabulary in one batch, the kanji practice words (about 5 per kanji, from Quartet and the Kodansha book) over the following days, and occasional stragglers, all inside 14 days. Tier 2 reads the log and needs no Anki sync, so a batch imported minutes earlier counts at once. The log records no deletions, so a card deleted in Anki stays in the window until N days pass, and the add-on's regenerate action fixes any sentence that used it. The same holds for a generation that never became a card, for example an add-on run canceled at the summary dialog, because the log is written at generation and the notes are written after the dialog is confirmed (**Decided 2026-11-30:** accepted, with no extra tracking). Regenerating a card adds new rows, and its N days start again from the newest row. After N days the review rule alone decides, and that rule is the long-term filter for the whole deck, including cards from other sources.

### 6.6 Validation loop (Decided)

1. After each generation, tokenize the sentence with fugashi and a UniDic dictionary.
2. Skip particles, auxiliaries, and punctuation by part of speech.
3. Treat numerals as known. Check the counter after a numeral like any other word: 三本 passes when 本 is a deck word, and 三階 is rejected when 階 is not. A suffix that directly follows a numeral token is a counter and is checked by the match rule of 6.5, and a suffix anywhere else is skipped. In 三人 the 人 is checked. In 三冊目 the 冊 is checked and the 目 is skipped. In 田中さん the さん is skipped, because no numeral comes before it, and 的 is skipped. Nouns such as 階 and 回 are not suffixes, so they are always checked (Decided 2027-01-01).
4. Match every remaining word against the known set plus the target by the match rule of 6.5 (Decided 2027-01-01). Multi-word expressions (頭がいっぱい, 風邪をひく) need phrase matching in addition to single-word matching.
5. When unknown words remain, or the reply fails the structural check (6.9: invalid JSON, a missing field, or no span in a sentence), retry. A retry continues the conversation. Every retry carries all earlier turns of the word, so the model sees every rejected word and problem. Its messages are the original user message, and then for each earlier attempt the text of its reply as an assistant turn, followed by a user message that names that attempt's unknown words or structural problem. The last message is always a user message. An earlier attempt whose reply has no text block, or whose text is empty or only whitespace, adds no turn, because an assistant turn with no content is not sent (Decided 2027-01-02). When no earlier attempt adds a turn, the retry sends the original user message alone. With the default of 3 retries, a call carries at most seven messages. Both system blocks (6.8) are the same on every attempt of a word (Decided 2027-01-01). The reply reader checks in this order: a reply that is not a JSON object is `invalid_json`; a sentence that is absent, not a string, empty, or whitespace only is `missing_field`; a sentence that cannot be encoded as UTF-8 (a lone surrogate in the model's JSON) is `invalid_json` too; and a sentence without a span is `no_span` (Decided 2026-12-23). A structural failure uses one of the `sentence_retries` like any other failed attempt. Network errors keep their own handling (6.14) and use none. An `anthropic.APIError` that remains after the SDK's retries (6.14) ends the loop: the loop makes no further attempt and uses no retry, and the step shows ✗. The failed call writes a row with the problem `api_error` and the number of the failed attempt (11.2). The keep order of step 6 applies to the attempts already made, so the best earlier reply is kept (valid structure with the fewest unknown words, then a reply with both sentences and a missing span), and the `api_error` row has `kept` 0. When no attempt returned both sentences, the `api_error` row is the kept row, and the card gets empty Sentence, Sentence Meaning, and Sentence Audio fields. In slice 6a there is one attempt, so the `api_error` row is the kept row with `attempt_number` 1 (Decided 2026-12-23).
6. After the maximum number of retries, keep one attempt and flag it in the log, in this order (**Decided 2026-12-19**): the reply with valid structure and the fewest unknown words; if no reply had valid structure, the reply that holds both sentences and has the fewest unknown words, flagged with its problem `no_span` (a card with a highlight problem still works); ties go to the earlier attempt. If no attempt returned both sentences (every reply was invalid JSON or lacked a field, or the call ended with an API error as in step 5), the card is created with Sentence, Sentence Meaning, and Sentence Audio empty, and the step is logged as failed with the reasons of the attempts. The summary lists that card in the "Cards created" group (12.2), and the add-on's sentence action (10, item 8) fills the fields later, so Devonte does not retype the expression, reading, or meaning.

Names, compounds, counters, and phrases need rules built through testing (section 14.2). **Decided:** 3 retries after the first attempt, so at most 4 generations per word, as a setting. In testing Sonnet needed at most 2 retries, and Haiku needed 3 once (循環). The number stays at 3 until real runs show otherwise (14.5).

**Matching rules found in testing (Decided).** A throwaway prototype checker was run against the existing sentences in Devonte's export. Each rule below was needed to keep correct sentences from failing:
- Skip prefixes, proper nouns, numerals, and every suffix that does not directly follow a numeral (step 3, Decided 2027-01-01).
- Join adjacent tokens that form a known compound (自転+車, 美容+院), up to 4 tokens.
- Accept a small allow list of grammar-like words: 成る, 為, 無い, 仕舞う, 積り, 済む, 未だ, そう, 方, 気, つ, さ, 余り, 有る, 居る, 来る, 為る, 事, 物, 其の, 此の, 彼.
- Variants of known words: a known word also matches with する, に, は, or な removed, and with the final い changed to く. Many words count as unknown only because the deck stores them with a suffix (勉強する, 練習する, 緊張する, 本当に, 一緒に, 多い).
- Cut UniDic lemmas at the hyphen (`引く-他動詞` becomes 引く).
- Compare a kanji lemma with a kana deck entry through the UniDic reading (居る and いる).

With these rules added in turn, the share of existing sentences that pass rose from 40.3% to 69.0%. These figures measure sentences written without a known-word constraint. The words still unknown are mostly words the deck lacks, such as 監督, 素晴らしい, 山, 川, 色々, チーム, loanwords, and names (宮崎駿 from Quartet chapter 1). The extra-known words file covers these.

**Rules added in the model tests (Decided 2026-11-26).** The checker was extended while testing Haiku and Sonnet sentences for target words from Quartet chapters 9, 11, and 12:
- **Target forms.** The target, the Expression on the card (4.2), is tokenized, and its surface, lemma, and written form are accepted in the sentence, together with the variants above. Its reading is compared by the match rule of 6.5: it is accepted when the sentence word is written in kana, and two kanji spellings never match through a shared reading, so 機械 does not pass for the target 機会 (Decided 2027-01-02). A conjugated target (思い切って, に対して) passes. A ［…］ bracket in the typed word is removed before lookup.
- **Auxiliary join.** A word followed by up to two auxiliaries is also checked as one unit (つまらない, so that it does not resolve to 詰まる).
- **Blanking (changed 2026-11-27).** The target (the Expression on the card) is replaced by the placeholder noun ゲーム when it appears verbatim in the highlighted span (よきにはからえ), and the checker always accepts ゲーム. A noun keeps a following particle tagged as a particle. With 、 in its place, UniDic tagged より as an adverb in 英語の、は日本語の、より多いです, and the checker rejected a correct 母音 sentence. Devonte confirmed on his machine that the 、 version gives 副詞 for より and the ゲーム version gives 助詞. Offline, over 376 Sonnet sentences from the test runs, 物 and 本 created new false flags by joining the next kanji (人物, 物音), and ＸＸ and ホゲ were flagged as unknown words themselves. ゲーム changed the 母音 sentence from rejected to accepted and flagged nothing new. A single kana in quotes is blanked (「お」), and stems from `checker_stems.txt` are replaced with 、.
- **Phrase matching.** A known expression with 2 or 3 content words is indexed by its sequence of readings. Particles, auxiliaries, prefixes, and suffixes are not content words, except a suffix directly after a numeral (the counter of step 3), which is one. In a deck phrase such as 三人家族 the 人 is a content word like 家族, so the phrase is indexed and can rescue a flagged 人 (Decided 2027-01-02). This handles UniDic's lemma variation (つく for 吐く, 付く, and つく). The builder makes the index together with the other checker lists for each request (11.5, Decided 2027-01-01), and it runs only on words already flagged unknown: windows of 3 and then 2 content words around the flagged word are looked up, and a match accepts the word. Rescues are logged. Known phrases such as シャワーを浴びる, 人気がある, 背が高い, and うそをつく were wrongly flagged in 6 of 10 test sentences without this rule. Limit: an adverb inserted into a phrase breaks the match, and the cost is one retry. Devonte keeps adding phrases to the deck as units, and adds individually known words to the extra-known words file.
- **Katakana (Decided 2026-11-29).** A token written wholly in katakana counts as known, unless the word is in `avoid_words.txt` (6.5). Proper nouns were already skipped.
- **Known gap.** A bare list of single kana (あ、い、う、え、お) is flagged.
- **Tokenizer versions.** UniDic versions can tokenize a bare kana verb differently (にごす splits as に + ごす on Devonte's machine). The app gives no match for kana input of a kanji word, so にごす is typed as 濁す there. `fugashi` 1.5.2 and `unidic` 1.1.0 are pinned (dictionary 3.1.0+2021-08-31, 775 MB after `python -m unidic download`), and CI restores the dictionary from a cache instead of downloading it on every run.
- **One tagger for each thread (Decided 2027-01-01).** Every thread that tokenizes uses its own fugashi tagger: the worker threads and the server threads that build the vocabulary for a request (11.5) (Decided 2027-01-02). Measured 2027-01-01 with 10 threads: one shared tagger gave wrong tokens in every run, and one tagger for each thread gave none. Loading a tagger takes about 5 ms.

### 6.7 Known-set source and empty-set guard (Decided)

1. The allowed vocabulary is the four sources in 6.5.
2. The prompt carries the grammar from `known_grammar.txt` (6.2) and no textbook vocabulary.
3. **Guard (Decided 2027-01-01).** Generation is refused when the deck has no known word, which means that the `known_words` table has no row with `is_known` 1. `extra_known_words.txt` does not count. The guard applies to every route that runs the checker: `/generate`, and from slice 9 the sentence action and the sentence check (10, items 8 and 9) (Decided 2027-01-02). The server checks this on every request to these routes, before any paid call, and refuses with status 422 and a string `detail` that tells the user to sync the known words first (11.5). The server keeps starting with an empty table, because it has to run to receive the first sync. The CLI (slice 8) checks at its start and stops with the same message. From slice 7 on, generation never runs without the checker, so there is no prompt-only mode.

**Known-words import script (Decided 2027-01-01).** Until the add-on exists (slice 9), a script fills the deck mirror: `scripts/import_known_words.py` (name **Proposed**). It reads the Anki export that 14.4 describes, named on the command line, and writes one row for every note of the export, including notes of the old type (Decided 2027-01-02). The note ID is the row number of the export, starting at 1, because the export has no note ID. Every row has `is_known` 1, because the export has no review data. The script converts each row by calling the function that the `/known-words` route calls (`field_text` for the Expression and the Meaning, `reading_to_kana` for the Reading), and it replaces the whole table in one transaction. It refuses an empty file. A note with an empty Reading is stored with an empty reading, as the route does today: the route checks the types and the keys of a row and accepts an empty field. The script runs inside the container with `docker exec`, because the database lives on the Unraid machine. The image holds no `scripts/` folder today (`Dockerfile`, `.dockerignore`), so the code task makes the script available in the container. The first sync from the add-on loads only the configured note types and replaces every row, so the rows of the script last until then (Decided 2027-01-02). Some rows mark as known a note whose Card 2 has not reached review, and that error ends with the first real sync.

**Slice 6a (Decided 2026-12-23).** The slice 6a pipeline takes the finished system prompt, which holds the known-word list, and runs without the checker, as a path used by tests and live checks (14.3). The guard of item 3 arrives in slice 7 and counts the deck's known words only (Decided 2027-01-01).

The earlier minimum known-word count and the textbook-vocabulary fallback are dropped. The known set is large (2,354 distinct expressions in the current export), and the single user adds words to the extra-known words file.

### 6.8 Prompt size (Decided for now)

The known list holds expressions only (6.5). The system prompt has two blocks (Decided 2026-12-31). The first is cached and holds the instructions, the grammar, and the known words from the deck mirror and `extra_known_words.txt`, which change only at a sync or when Devonte edits a file. The second comes after the cache marker and holds the recent words and the words of the imported file (tiers 2 and 3), so a card that finishes during a run never changes the cached block. The builder writes the lists in a fixed order (sorted), so equal inputs give an identical first block and the prompt cache hits across requests (Decided 2027-01-01). With the prices of 6.13 and a prompt of about 8,700 tokens, a cache miss costs about $0.022 for the prompt part of a word against about $0.001 for a hit, which is about $2.90 against $0.12 for a chapter of 135 words (estimates). With 2,358 expressions and the cumulative grammar list, the test prompt is about 21,600 to 21,800 characters, and meanings are not sent. The v4 test prompt, with the 179-point grammar file, is 20,011 characters. Measure tokens with the token-counting endpoint once the app builds the real prompt. Prompt caching is already in use.

### 6.9 Formatting and highlighting (Decided)

The colored-span method stays. The model wraps the target word in a span in both the Japanese and the English sentence, and the reference code checks only that a span exists in each. Across hundreds of generated cards this has worked with very few misses.

**Rejected: a target check on the highlighted span (Decided 2026-12-19).** The design considered checking that the Japanese span holds the target: the span would pass when it contains the Expression on the card (4.2), or when it shares a written form or reading with a content word of the chosen entry. It is not built. The prompt asks the model to wrap the target in the form it takes (6.13), and the reference implementation, which checks only that a span exists, produced very few misses over hundreds of cards, with one wrong highlight on record (6.11). The 6.13 review of about 210 Sonnet sentences lists no wrong Japanese highlight. The test round's version of the check rejected correct sentences (にごす and どうし typed in kana), and each rejection costs a retry. A wrong highlight is fixed by regenerating the card with the add-on's sentence action (10, item 8). A check is added if wrong highlights appear in use.

**Pitch color (Decided).** The model always writes its spans in the type-0 color, and the code sets the final color after generation. One function finds each `color: rgb(...)` inside a span in the Japanese and English sentences and replaces it with the color for the card's pitch type (5.1). The match accepts any spacing in the rgb value, because the reference's exact-string swap fails if the model writes `rgb(177,156,217)`. A reply with no colored span in either sentence fails the structural check and goes through the retry loop (6.6). The reference already swaps colors in code for cards loaded from the database. The pitch is resolved before generation, so the type is known when the sentence arrives. The Pitch Formatting Number leaves the prompt and the user message.

**Rejected: a gloss check on the highlighted English span.** The idea was to require the highlighted English words to contain a word from the selected sense's glosses. The English highlight is often a paraphrase (for 格が上がる, "to be promoted to a higher rank", a sentence highlighted "raises his status"), so such a check would reject correct sentences and push the model toward literal wording. Highlight quality is handled in the prompt and through review tags (6.11).

### 6.10 Other open prompt items

- Style examples in the prompt, so sentences read like the textbooks' example sentences.
- Moving the grammar-scope check to the end of the prompt.
- A stated vocabulary rule: done in v3 (6.13).
- A line that allows katakana loanwords: decided 2026-11-29 (6.5), written and tested in slice 3 (prompt v5, 6.13).
- A line saying the learner hears the sentence without seeing it (Card 2) and must work out the target from context. Tested as a v6 test line and rejected 2026-12-20 (6.13).
- A line requiring a reason or result clause to connect logically (the 誇り sentence). Not added, because Devonte did not mind that sentence. Add it if the problem recurs.
- A line for fixed patterns that need a particle (兄とともに). Not added. Add it if the problem recurs.

### 6.11 Sentence quality findings (Decided: the prompt needs a major rewrite)

Devonte reports that the current sentences often do not help him, and the prompt needs substantial work. Examples collected so far, kept as context for the new prompt and as material for its tests. More examples are added as he finds them.

| Word | Meaning | Finding | Tags |
|---|---|---|---|
| 全般 | (see card) | The sentence used a different sense than the card's. The highlighted words did not match the meaning. The sentence gave no context for the target. | sense mismatch, highlight mismatch, no context |
| 付録 | appendix; supplement; extra | The sentence is about a magazine with a bag and did not convey "supplement" to him. The sentence used the last meaning listed, which he had not read, and he withdrew most of the complaint after reading it. The word used for magazine (雑誌) is not in his known set. | minor sense issue, unknown word |
| 格が上がる | to be promoted to a higher rank | Devonte did not like the sentence ("a film director released a work that raises his status"). The highlight "raises his status" is a correct paraphrase of the meaning. | none assigned |
| (suspended card) | | The model highlighted the wrong words ("works by young directors"). Devonte suspended the card. The word was not recorded. | highlight mismatch |

**Proposed tag scheme** for flagging generated sentences: unknown words, sense mismatch, highlight mismatch, no context, too complex, unnatural.

Test findings from the model runs are in 6.13.

Open for the rewrite: whether the one-sense input (6.13) is enough for the sense mismatch (全般), whether the unknown-word loop (6.6) is enough for the vocabulary problems, and how the prompt should handle glosses of one sense that differ in nuance (the 付録 case).

### 6.12 Proxy test of the loop (2026-11-26)

A first test before the real prompt: a different model wrote one sentence for each of 28 words from Quartet chapter 4, and the prototype checker verified them. 27 of 28 passed on the first attempt (96%), and the one failure (生活費) passed on the second retry. The test used no real prompt, so it supports only the design of the loop. The real measurements are in 14.5.

### 6.13 Model, prompts v3 to v6, sentence review, and cost (Decided 2026-11-26, v4 accepted 2026-11-27)

**Model (Decided).** `claude-sonnet-5-5`. Its first-attempt pass rate on the vocabulary check was about 98%, against 67 to 71% for Haiku on the same words, and Haiku's sentences had more quality problems (14.5). Sonnet returns a thinking block before the text block, so the code reads the first block of type text, and thinking tokens count against `max_tokens` (the tests used 4,000). Cost per card was not measured, and Devonte does not weigh it (as of 2026-11-27). Costs were measured on 2026-12-20 (Model and cost, below), and Devonte weighs them.

**Prompt v3 (Decided as the working prompt).** The reference `system_prompt.txt` with these changes:
1. A vocabulary and grammar scope section that names the Known words list and the Grammar list. Words outside the known list are not allowed, except particles, auxiliaries, numerals, names, and conjugated forms of listed words.
2. A target-expression section. The Meaning is a dictionary gloss that can list several senses, most common first. The model uses the first listed sense and writes the English as a natural translation in context, not as the gloss text. A suffix or attaching word (同士, 的, 側) comes with the word it attaches to.
3. A highlight rule. Wrap the target expression only, in the form it takes, with its conjugation endings and without surrounding particles. Any written form (kana or kanji) is allowed. Each occurrence is wrapped when the target appears more than once. The English words that translate the target are wrapped the same way.
4. A translation rule. The English translates the Japanese as written, and an idiom gets the natural English equivalent (声をあげる in a startled context is "cried out").

The output format, the sentence requirements, and the pitch formatting are unchanged.

**Meaning in the app (Decided).** Generation receives exactly one sense, the one chosen at the sense prompt (4.3), as a flat list of its glosses joined by "; ", as the reference does. The v3 line "can list several senses, most common first, use the first listed sense" describes input the app never sends, so the v3 results below used a different Meaning format from the app's.

**Prompt v4 (Accepted 2026-11-27).** v3 with these changes:
1. The Meaning line becomes: "The Meaning lists the English glosses of one dictionary sense, separated by semicolons. They are alternative wordings of the same sense. Use that sense. Write the English as a natural translation of the sentence in context, not as the gloss text."
2. The model always writes the type-0 color, and the code sets the final color (6.9). The five color lines and the Pitch Formatting Number leave the prompt and the user message.
3. The JLPT line is removed.
4. The prompt names the two sections the app builds: "Known words" (the allowed vocabulary of 6.5, expressions joined by 、) and "Grammar list (closed)" (the contents of `known_grammar.txt`).

The v4 test round sent the first JMdict sense that applies to the typed word as a flat list, used `known_grammar.txt` (grammar through Quartet 3, 179 points) with target words from later chapters, and kept the Quartet 12 seed 2 words for comparison. The user message was `Expression: <word>; Meaning: <glosses>`, with no pitch number.

**Results with v4 (Sonnet 5.5, `haiku_test_v4.py`, accepted 2026-11-27).**

| Run | First attempt |
|---|---|
| Quartet 12, seed 2 | 30 of 30 |
| Quartet 11, seed 1, run 1 | 28 of 30 |
| Quartet 11, seed 1, run 2 (timing added) | 28 of 30 |
| Quartet 11, seed 1, run 3 (target blanked with ゲーム) | 29 of 30 |

The Quartet 12 run had a span in both fields and the type-0 color on every sentence. The Quartet 11 misses were test artifacts: にごす typed in kana fails the highlight check, because the script compares the span with the typed word and the sentence used 濁す (the app gives no match for kana input of a kanji word, so にごす is typed as 濁す there), and 母音 had a bare vowel list (the known gap in 6.6) and, with 、 as the blank, a rejected より (changed in 6.6). 弱い was a real unknown word in a sentence. The prompt is 20,011 characters with the 179-point grammar file.

**Sentence review findings with v4.**
- Stiff or awkward English: 大前提 ("basic premise") and 進行方向.
- Added word in the English: 向かい合って became "sitting face to face".
- Wide English highlight: 運行.
- Weak context by ear: 学長 and 欧米人.
- Plain: 母音.
- The other sentences read naturally.

**Prompt v5 (Accepted 2026-12-20).** v4 with one bullet added to the "VOCABULARY AND GRAMMAR SCOPE" section, directly after the Known words bullet:

"- Katakana loanwords are also allowed, even when they are not on the Known words list, if an English speaker would understand them by ear (for example チーズ, タクシー, エレベーター). Do not use a katakana word whose meaning differs from its English source."

It is the line decided in 6.5. The constant `PROMPT_VERSION = "v5"` in `jido.sentences.prompt` names this version in the log header and the `prompt_version` column of the attempt rows (11.2, 12.2; Decided 2026-12-23). No test pins the whole prompt text. The tests check its structure (the sections, their order, the Meaning line, the highlight format, the single type-0 color, and the katakana line's place), and other prompt changes are covered by `git diff` and `/code-review` before each pull request.

**Prompt v6 (Decided 2027-01-01).** v5 with the "VOCABULARY AND GRAMMAR SCOPE" section extended to name a third list, the recent words. The list sits in the second system block (6.8) and holds the recent words and the words of the imported file (6.5). The second block is left out when it holds no words. The exact wording is written in the code task of slice 7 and reviewed there. `PROMPT_VERSION` becomes "v6". This version does not contain the v6 test line rejected on 2026-12-20, below.

**Rejected: a v6 test line (Decided 2026-12-20).** The line tested was: "The learner hears this sentence without seeing it, and must work out the meaning of the target expression from the other words alone. Build the sentence around a situation, cause or result that only this meaning completes." It went into the sentence requirements for one 30-word run and gave 11 of 30 `no context` tags against 8 of 29 for v5, which is inside the spread between runs. It is not adopted.

**Review of v5 (2026-12-20).** Devonte reads the Japanese sentence alone, tries to infer the target, and tags `no context` when he fails, because Card 2 plays the expression, a silence, then the sentence. Each run used Quartet 12 seed 2 (30 words), one sequential call per word with no retries and no vocabulary check.

| Run | Model | Prompt | Valid replies | Tagged no context | Other tags |
|---|---|---|---|---|---|
| 1 | claude-sonnet-5-5 | v5 | 29 of 30 (同士 `invalid_json`) | 8 of 29: 計算, お互い, 管理, 誇り, 無視, 大前提, 低地, 進行方向 | 1 highlight mismatch (側) |
| 2 | claude-sonnet-5-5 | v5 plus the v6 test line | 30 of 30 | 11 of 30: 計算, 周囲, 敵, 同士, 勝手に, 恐ろしい, 誇り, 無視, 狩猟, 側, 進行方向 | none |
| 3 | claude-opus-5-5 | v5 | 30 of 30 | 7 of 30: 勝手に, 誇り, 無視, 低地, 狩猟, 国内外, 進行方向 | none |

**Review findings with v5.**
- 同士 failed once with `invalid_json`. Ten reruns of 同士 gave 10 of 10 valid replies, so the failure did not reproduce.
- The spread between the two Sonnet runs (8 and 11) is the noise level for a 30-word run. One run per model does not separate Sonnet from Opus by count.
- Opus produced sentences Devonte rated well for 計算, 周囲, お互い, 管理, 恐ろしい and 側, and worse ones for 狩猟 and 国内外.
- Devonte attributes some flags to the word itself, which no sentence reveals by ear: 誇り, 無視, 低地, 進行方向, and 勝手に (the sentence works without the target).
- Repetition: each call is independent and no temperature is set (the API default), so the model picks the typical scene for a word. Seen in the runs: 山 in three sentences, 台風 twice, 電車 three times. 山 is on the extra-known list, but the extra words were not in that prompt, so the model used a word outside the closed list. A random setting word chosen by the code is not adopted, and is revisited only if repetition bothers Devonte on real batches (15, item 41).
- A card word stored in kana (えんぴつ) appears in kana in the sentence, because the known list holds the deck's spelling.

**Model and cost (Decided 2026-12-20).** The default stays `claude-sonnet-5-5` (11.7). Opus 5.5 (`claude-opus-5-5`) was tested and stays available by changing `model` in `jido.toml`. Fable 5.2 (`claude-fable-5-2`) was not tested, because the remaining flags belong to the words and not to the model.
- Prices per million tokens from the Anthropic pricing page, checked 2026-12-20: Sonnet 5.5 input $2, output $10, 5-minute cache write $2.50, cache read $0.10; Opus 5.5 $4, $20, $5, $0.20; Fable 5.2 $8, $40, $10, $0.20. The page does not state how thinking tokens are billed, so the estimates use the reported `output_tokens`.
- Measured: the prompt with the 179-point grammar file and 2,433 known expressions is 21,229 characters (about 8,700 tokens, roughly 2.45 characters per token). Mean output tokens per sentence were 665 (Sonnet v5), 690 (Sonnet with the v6 test line), and 491 (Opus).
- Estimated cost per 30-word run: Sonnet about $0.25, Opus about $0.39. Per word: Sonnet about $0.008, Opus about $0.013. For a chapter of 135 words (the average of Quartet chapters 4 to 12, which hold 1,225 words): Sonnet about $1.15, Opus about $1.85, including 5% for retries and excluding audio. These are estimates until the Console usage page shows the Opus run.

**Meaning format in the v3 tests.** The test script sent the first three senses of the entry from the local JMdict file, numbered when there are several. The textbook glosses in the chapter files were wrong or misleading for two words (大前提 "major premise" is the logic sense, and 勝手に "at someone's convenience"), and the model carried them into the sentence or the English. In the app the user chooses the entry and the sense (4.3), and generation receives only that sense. The prompt line "use the first listed sense" then applies to a single sense, and its wording can become "the Meaning is the dictionary sense to use".

**Results with v3 (Sonnet, JMdict senses).**

| Run | First attempt | After retries |
|---|---|---|
| Quartet 12, seed 2 | 30 of 30 | |
| Quartet 11, seed 1 | 27 of 30 | 29 after 1 retry, 30 after 2 |
| Quartet 9, seed 1 | 30 of 30 | |

The three Quartet 11 misses were 弱い (not on the known list, a real miss), a bare vowel list (checker gap), and a tokenizer difference for にごす (6.6). With the original prompt, Quartet 12 seed 2 scored 29 of 30, and the miss was どうし typed in kana, where the highlight check required the typed spelling.

**Sentence review findings (tags from 6.11).**
- Sense mismatch, fixed by the meaning format: 大前提, 勝手に.
- Translation, fixed by the translation rule: 声をあげる.
- Missing particle: 私は兄ともに日本へ来ました (should be 兄とともに). The checker does not see grammar errors.
- No context by ear, swappable: 膝 (足 fits 昨日たくさん走ったから、___が痛いです equally) and 学長 (a speech at a graduation ceremony).
- Highlight: 喚起, where the English highlight "called" covers part of "called on everyone to be careful". A split English highlight (て欲しい: "want" and "to") is acceptable to Devonte.
- Translation, minor: おぼれる ("started drowning"). The English field holds untranslated Japanese in the 慣用語 sentence, and Devonte accepts it because the sentence works as an audio card.
- Unnatural, minor: the word order of きっぱりと, and 雨をのがれました.
- A card gloss can be wrong: フミフミ was glossed "to step on" in the textbook list, and the accurate gloss is "kneading".
- Weak link between clauses: 誇り. Devonte did not mind it.

### 6.14 Generation time and workers (Decided 2026-11-27)

**Measured (Sonnet 5.5, prompt v4, 35 attempts for 30 words).** 6.2 s per attempt on average (median 6.2, max 8.7), at about 710 output tokens per attempt. 7.3 s per word including retries, with a worst case of 26.1 s (4 attempts). Total generation time was 218 s, which is about 12 minutes for 100 words one after another.

**Pool.** The reference hands each word to a `ThreadPoolExecutor(max_workers=5)` with `submit`. The main thread is not blocked, so words beyond the fifth wait in the pool's queue and start when a worker finishes. The cost is at the end of a run, where a queue of no-input words takes rounds of 5. Estimated generation time for 100 words, with no audio or database steps:

| Workers | Time | Throughput |
|---|---|---|
| 1 | about 12 min | 8 words/min |
| 5 | about 2.4 min | 41 words/min |
| 10 | about 1.2 min | 82 words/min |
| 20 | about 37 s | 164 words/min |

The wait after the last word is resolved is the queue plus one word (about 7 s, up to about 26 s with retries) plus its audio. The worker count is the setting `worker_count` (11.7), with a default of 10.

**Limits (checked 2026-11-27).** The Anthropic rate-limits page lists Sonnet 5.5 on the Start tier at 4,000 requests and 400,000 output tokens per minute, and on the Build tier at 10,000 and 1,000,000. 10 workers need about 97 requests and 69,000 output tokens per minute, and 20 workers need about 194 and 138,000. The tier of Devonte's account is shown in the Console. Limits are a token bucket, and a sharp increase in traffic can return a 429 even under the limits, so the app retries on 429 and honors the `retry-after` header.

**Sentence call (built 2026-12-19, recorded 2026-12-20).**
- `jido.sentences.call` has `make_client(api_key)` and `generate_reply(client, system_prompt, user_message, model, max_tokens)`. The client is `anthropic.Anthropic(api_key=..., max_retries=5, timeout=Timeout(30.0, connect=5.0))`. The call sends the system prompt as one text block with `cache_control` `{"type": "ephemeral"}` and one user message, calls `client.messages.create` once, and returns the response object. The module has no retry loop and catches nothing. Slices 6a and 6b send this one block, with an empty known-word list. Slice 7 changes `build_system_prompt` and `generate_reply` to send the two blocks of 6.8, with `cache_control` on the first (Decided 2026-12-31). `generate_reply` also takes a list of messages in place of one user message, because a retry sends the earlier turns (6.6 step 5, Decided 2027-01-01).
- The Anthropic SDK (pinned `anthropic==2.23.0`) retries 429, 408, 409, 5xx and connection errors, honors `retry-after` and `retry-after-ms`, and backs off from 0.5 to 8 seconds with jitter. This meets the line above on 429 and `retry-after`. The SDK's default of 2 retries is raised to 5.
- **Timeout (Decided 2026-12-31).** The wait for a reply is limited to 30 seconds, the module constant `REQUEST_TIMEOUT_SECONDS = 30.0`, in place of the SDK's default of 10 minutes. The connect limit stays at the SDK's default of 5 seconds, the module constant `CONNECT_TIMEOUT_SECONDS = 5.0`. The client passes both in one `anthropic.Timeout`, because a plain float applies to every network phase and would have raised the connect limit to 30 s. The SDK applies the limits to each network phase (connect, write, wait for data) and not to the attempt as a whole. This call does not stream, so the wait for data is the wait for the whole reply, and 30 s means 30 s without a reply, about three times the longest attempt measured above (8.7 s). A timeout counts as a connection error, which the SDK retries, and a persistent one ends as the API error step. The add-on's `request_timeout_seconds` (10) covers one whole request, and a word that times out at the add-on is listed as Failed. The timeout was built on the branch `fix/sentence-call-limits`, and one test checks the timeout and `max_retries` together.
- **Retries (Decided 2026-12-31).** `max_retries` stays at 5, because a 429 burst with 10 workers returns at once and needs the retries. The worst case is a server that accepts the connection and then stays silent for 30 s on all six attempts: with the SDK's backoff of 0.5 to 8 s between attempts, one word can take about 195 s (estimate), longer than the add-on's `request_timeout_seconds` of 120 s. The word is then listed as Failed at the add-on, and the server finishes it later and stores its row. The cost is one word. For a server that never accepts the connection, the time depends on the number of network addresses that the host name resolves to, because Python applies the 5 s connect limit to each address, one after another. With one address, six attempts of 5 s plus the same backoff take about 45 s. Each further address adds 5 s per attempt, so two addresses take about 75 s (estimates, Decided 2026-12-31).
- Sonnet 5.5 replies start with a thinking block (empty `thinking` text and a long `signature`) before the text block. Thinking tokens count in `output_tokens` (the live fixture: 623 output tokens, 499 of them thinking). The reply reader uses the first text block. The default `max_tokens` is 2500 (`DEFAULT_MAX_TOKENS` in `settings.py`, 11.7), lowered from 4000 (Decided 2026-12-31). The measured rate is about 115 tokens per second (710 output tokens in 6.2 s), and thinking tokens count in `max_tokens`. A reply of 4000 tokens takes about 35 s, so it would hit the 30 s timeout before it could return `stop_reason` `max_tokens`. A reply of 2500 tokens takes about 22 s, about 2.5 times the longest measured attempt (8.7 s, about 1,000 tokens). The settings default and the tests that pin it were changed on the same branch as the timeout. A reply with `stop_reason` `max_tokens` is read like any other reply: the cut-off text fails the reply reader as `invalid_json` and uses a retry (6.6). It gets no problem code of its own, so no migration is needed (Decided 2027-01-01).
- The reply reader's problem codes are `invalid_json`, `missing_field`, and `no_span` (6.6, 11.2). They stay three, and the pipeline writes the fourth code, `api_error`, for a call that returns no reply after the SDK's retries (6.6, 11.2).

---

## 7. Pitch accent and furigana

**Lookup keys.** Both lookups use the Expression on the card (section 4.2) plus the resolved reading.

**Pitch.** Kanjium `accents.txt` has tab-separated expression, reading, and pitch numbers (CC BY-SA 4.0, attribution in section 16). The first number is used. It is the downstep position: 0 means heiban, 1 atamadaka, the final mora odaka, and anything between nakadaka. The loader drops the bracketed part-of-speech labels that precede some numbers (`結構 (名)0,3,(形動;副)1` gives 0), compares readings in hiragana, and keeps the first row when a key repeats. A row with an empty reading is keyed by its spelling alone, so it can describe any entry with that spelling. Some rows list several numbers, and a card in the deck can hold a later one (the row for ごみ箱 is `0,2,3`, and one deck note stores 3); the design uses the first.

**Pitch Type and diagram (Decided 2026-12-12).** With downstep d and mora count n: d = 0 gives type 1, d = 1 gives type 2 (checked before the odaka rule, so a one-mora word with d = 1 is type 2), d = n gives type 4, any other d from 2 to n − 1 gives type 3, and a d above n is an error. A kana followed by a small ゃゅょゎ or ぁぃぅぇぉ, in hiragana or katakana, or by the katakana ヵ or ヶ, forms one mora, and っ, ー and ん each count as one mora. The card's Pitch Type field stores the type from 5.1 (0 none or skipped, 1 heiban, 2 atamadaka, 3 nakadaka, 4 odaka) and has no connection to a mora position. A skipped pitch gives an empty Pitch Accent field and type 0, so every Jido-made card with type 0 has an empty diagram. The SVG has one dot per mora plus one for the particle that follows. Heiban is low and then high through the particle, atamadaka is high and then low, and the other types are low, high through the downstep mora, then low. The last dot is hollow. The SVG text and the type match the reference implementation (commit 65acd37) for all 1,818 deck notes that have pitch data, a comparison between the new code's output and the old code's output on the same inputs. The rebuild escapes HTML characters in the reading and gives a small kana at the start of a reading its own mora, neither of which the reference does. Manual entries set `pitch_manual`. Stored Pitch Accent fields can be wrapped in `<!-- user_accent_start -->` and `<!-- user_accent_end -->` comments (1,356 of the stored diagrams in the deck export); the add-on (10) must read and rewrite the field with these comments in mind.

**Pitch lookup order (Decided 2026-12-12).** The file has rows with a reading (`此れ    これ    0`) and rows with an empty reading (`これ        1`), and the two kinds can disagree for one word. The lookup tries these steps in order and uses the first row found:
1. The row for the Expression on the card (4.2) with the chosen reading.
2. Rows for the entry's other written forms with that same reading: kanji forms the reading applies to, and kana forms that are the reading (as defined in step 4). Common forms come first, then the rest, each group in the dictionary's listed order with kanji forms before kana forms. The comparison of readings ignores the difference between hiragana and katakana.
3. The empty-reading row for the Expression, for an Expression without kanji.
4. Empty-reading rows for the entry's other kana written forms that are the reading, in the order of step 2, only when the kana spelling belongs to exactly one JMdict entry (counting entries that have the spelling as a kanji text or a kana text). A kana form spelled exactly as the reading counts. A form in the other script counts only when no exactly spelled form exists.

The lookup key is the Expression on the card (4.2). The card keeps its Expression, and the detailed log notes which form supplied the data. The manual downstep prompt appears only after all four steps find nothing. It asks for a number from 0 to the mora count of the reading, or skip, and asks again on an invalid entry (4.3, 4.4). Examples: これ (the pronoun) takes 0 from the row for 此れ, and the interjection これ takes 1 from its own empty-reading row; ゴミ箱 takes 0 from ごみ箱; おいしい takes 0 from 美味しい; 遇う read あしらう takes 3 through step 4, because あしらう has one owner; 麦酒 read ビール finds no row, because ビール belongs to two entries, and goes to the manual prompt.

**Measurements (pinned data: accents.txt with 124,137 rows, JMdict 3.6.2 dictDate 2026-11-23).** An earlier draft gave 128 entries from a dictionary scan whose script was not kept. The figure could not be reproduced and is replaced by these. Counting only kanji written forms, 58 entries have a common written form without a row while another form with the same reading has one (ゴミ箱 is one); counting kana spellings as written forms, the figure is 16,940. Over the 516,423 pairs of a written form with a reading that applies to it, the four steps supply 107,940, 103,418, 17,096 and 286 results, and 287,683 pairs find no row. Ranking rows that carry a reading above empty-reading rows moved 625 pairs from the Expression's own row to a sibling's row, and 218 of them changed number. Step 4's restriction to one owner removes 389 results that the unrestricted kana-sibling rule would give. Where an entry has both a kanji row and an empty-reading kana row, the numbers agree in 594 of 903 pairs (65.8%): 49 of 51 where the kana spelling has one owner, and 545 of 852 where it has several.

**Known limit (Decided 2026-12-12).** Step 3 trusts the kana spelling of the Expression. When several entries share the spelling, the number can belong to another word. Among the 85,338 (typed kana, entry, reading) pairs that the first lookup can return, step 3 supplies 16,709 results and 1,672 of them have a shared spelling. In the deck, 109 notes get their result from step 3, 12 have a shared spelling, and all 12 match the stored downstep. An owner check at step 3 would send those 1,672 pairs to the manual prompt and was not adopted. A wrong number is corrected in Anki. **Decided 2026-12-13:** a row whose downstep exceeds the mora count of the chosen reading counts as missing at its step, and the lookup continues with the next candidate and step. One row in accents.txt does this (言論機関 げんろんきかん `8,7`: the first number is 8, and the reading has 7 morae). It ends with no row, so the manual prompt appears.

**Furigana.** JmdictFurigana `furigana.json` has `text`, `reading`, and `furigana` segments (`ruby` and `rt`), with a row for each written form and reading. The lookup uses the Expression on the card (4.2) plus the resolved reading. **Decided (Draft 15):** no fallback to other written forms, since the ruby text differs between spellings. When a kanji word has no row, the reading appears in plain kana and the log records "no data found" or "mismatched reading". An Expression with no kanji (ルート, ツアー, ダウンジャケット, or a usually-kana word typed in kana such as おいしい) needs no furigana. The log records "not applicable" and counts the card as complete. For a word with no kanji, the Reading field holds the reading in plain kana, as the dictionary lists it. The rule depends on the Expression on the card, not on whether the entry has kanji forms.

---

## 8. Audio

- Azure TTS voice `ja-JP-NanamiNeural`, mp3 at 24 kHz, 160 kbps, mono.
- **Expression audio (Decided).** Synthesized from the Expression on the card (4.2), which the engine receives as written. The reference sends the Jisho slug, which can be a different spelling from the typed word. **Decided 2026-12-13:** the file name is `jido-` plus the SHA-1 of `Expression_reading`: the Expression on the card, which is the typed form (`user_input`, 4.4), an underscore, and the chosen reading. The key uses the raw Expression, the text the speech engine receives, and HTML escaping (5.1) applies only to the stored field, when the card is assembled. The field-text function (5.1) works on stored fields only. It is the key the reference used (`user_input_reading`), and 699 of 704 deck notes with a `jido-` name reproduce their stored name, so existing audio files stay valid. The other 5 differ from their stored name: four were edited after their audio was made (the typed form of 下ろす, 日ごろ and 御来光, and the reading of ゴミ箱), and the cause for 話の種 is unknown. After a stripped する or な, the reference's typed text was already the stripped form, so those names match too. A mispronounced card is repaired afterward with the add-on action in section 10 (item 6): the add-on sends the card's Expression and Reading, and the server speaks the Expression wrapped in `<sub alias="reading">`.
- Sentence audio is synthesized from the cleaned sentence. The cleaning strips the sentence's HTML tags first, with the pattern `<.*?>` in `jido.audio.names`, and then unescapes HTML entities with `html.unescape`. The cleaned text is what Azure speaks and what the file name hashes: the file name is `jido-` plus the SHA-1 of that text. This order keeps an escaped `&lt;b&gt;` as the literal text `<b>`. A sentence that contains an HTML entity gets a different file name than the reference gave it, because the cleaning unescapes the entities after it strips the tags.
- **Writing audio in the add-on (Decided 2026-11-30).** The add-on keeps the decoded audio in memory and writes the files with `col.media.write_data` after the final check of the summary dialog (10). Anki leaves an existing file of the same name and different contents in place and stores the new one under a changed name (the original plus a hash), and `write_data` returns the name it used. The note always receives that returned name. A repaired recording therefore has a new name, and the old file stays unused until Anki's Check Media removes it. A file with identical contents keeps its name. Media files are written outside Undo (10).
- `synthesize` (`jido.audio.synthesis`) makes up to `audio_retries` retries after the first attempt (11.7), and every failed synthesis, a 429 included, is retried. Before retry n it waits `first_wait * 2 ** (n - 1)` seconds, where `first_wait` is `audio_first_wait_seconds`, and no wait follows the last attempt. A completed result without audio counts as a failed attempt. A `RuntimeError` from the SDK counts as a failed attempt and is retried like any other failure. Other exception types propagate. A failure leaves the field empty on a new card and logs the step as failed. In the add-on, a failed step leaves the field as it was (10).
- `write_audio` (`jido.audio.files`) writes the bytes to a temporary file in the same folder, which then replaces the final file in one step, so the final file is always one whole clip. A process killed during the write can leave a `.tmp` file in the audio folder, an accepted gap (15, item 46) (Decided 2026-12-23).
- Known limitation: rare mispronunciation for kanji with several readings (the investigation started from 三ヶ月 read as みこぜ).

**Findings from the Azure documentation.**
- `<sub alias="...">` is supported for text substitution, and no locale restriction is stated.
- `<phoneme alphabet="sapi" ph="...">` is defined for ja-JP with a katakana-based phone set. The documentation does not describe pitch accent or downstep marking for Japanese. Its examples show a `'` stress marker, and in the sapi alphabet the stress symbol goes after the syllable. A phone the engine does not recognize returns HTTP 400.
- Custom lexicons are PLS XML files at a public URI, with a 100 KB limit, one locale per lexicon, and no phrase-level pronunciation. Per-locale support is listed in footnotes, and support for `ja-JP-NanamiNeural` could not be confirmed.
- Switching to `speak_ssml_async` requires XML escaping of the text and handling of HTTP 400 responses.
- The reference shares one `SpeechSynthesizer` across its 5 worker threads. A burst test on 2026-11-27 (60 calls from 5 threads on one shared synthesizer) finished in 21.0 s (172 calls per minute) with every call succeeding. The test records only that each call completed.
- The slice 4 live test (`tests/live/test_audio_call_live.py`) was run by hand on 2026-12-22. It sent 60 synthesize calls from 5 threads on one shared synthesizer, every call returned audio with no error, and the run took 8.12 s.
- The same test with 10 threads was run by hand on 2026-12-23. It sent 60 synthesize calls on one shared synthesizer, every call returned audio with no error, and the run took 7.91 s. The rebuild shares one synthesizer across its worker threads, as the reference does (Decided 2026-12-23).
- fugashi with UniDic gives readings without Sudachi or MeCab. UniDic readings can be wrong, and a kana alias may change accent phrasing.

**Voice (Decided 2026-11-27).** One voice, `ja-JP-NanamiNeural`, for every card, set by `voice` in `jido.toml` (11.7). About 10 existing cards carry another voice. Considered and not adopted: a random voice per card from a list, and several recordings per card with a template script that picks one at review. The Anki forum documents the script technique (it clicks a randomly chosen replay button) and one user reports a slight delay on AnkiMobile. The extra recordings need extra note fields and a larger audio repair action (10, item 6). The research on talker variability (high variability phonetic training, with a 2025 meta-analysis of 79 studies) uses human talkers and trained sound contrasts. A study of synthetic voices on vocabulary cards was not found, so no benefit is established for this use. Revisit only if proven evidence appears. The Azure ja-JP neural voices include Nanami, Aoi, Mayu, and Shiori (female) and Keita, Daichi, and Naoki (male). No comparison of their pitch accent handling was found.

**Rate limits (Decided 2026-11-27).** The Speech quotas page lists real-time text to speech on the Free (F0) tier at 20 transactions per 60 seconds, not adjustable, and on Standard (S0) at 30 transactions per second by default. Devonte's resource shows the Free tier in the portal. The burst test ran 60 calls in 21 s with no failure, and his runs of up to 150 words finish in under 10 minutes, so the documented F0 limit is not observed on this resource. The audio step retries with backoff on every failed synthesis, a 429 included, because Microsoft states that most 429 errors for standard voices come from voice capacity in the region, not from quota limits, and that applies on any tier. It has no rate limiter by default. At the measured 172 calls per minute, 200 calls (a 100-word chapter) take about 70 s. The free tier includes 0.5 million neural characters per month, which covers the deck, and usage on the free tier is throttled at the limit with no overage charge.

**Expression audio decisions (Decided)**
- The default stays the written word. An automatic alias was considered and rejected. Counted over the Genki and Quartet lists in the reference repository, 120 of 2,350 words with kanji (5.1%) have more than one common reading in JMdict. That is more than the 10 to 20 mispronunciations Devonte has heard, and the engine reads most of those words correctly today. A kana alias removes the kanji context the engine uses for accent, and Azure's documentation does not say how the accent turns out. A test that flags words whose card reading is not marked common flags about 25% of words, because the common flag is absent from many ordinary readings (一分 いっぷん, 九時 くじ).
- A persistent override list is dropped for expression audio. A word gets one card, so a list entry would be used only on regeneration.
- The repair is the per-card add-on action (section 10, item 6).

**Sentence audio (Decided).** Jido has no tooling for a mispronounced word inside a sentence. The occurrence is extremely rare, and single-character words with several readings are mostly read correctly in a sentence. When it happens, Devonte retypes the mispronounced word in hiragana within the sentence and regenerates the audio with the HyperTTS add-on, as he does today. A word-to-reading override list is not built.

**`<phoneme>` test (Decided 2026-11-30).** A throwaway script (`phoneme_test.py`) synthesized the pairs 雨 and 飴, 橋 and 箸, and 札 read two ways, with a `'` after the downstep mora, in katakana and in spaced notation. Devonte listened on his machine. The pitch did not change in either notation, so the `'` marker has no effect on ja-JP-NanamiNeural (hiragana notation was not tested). The tag does control the reading: 札 with `ph` for ふだ and for さつ read as written. The plain 札 reads ふだ when spoken alone and さつ inside a sentence. Decided: expression audio stays on `<sub alias>` (section 10, item 6), and no `<phoneme>` is used for sentence audio. A pitch control for the audio is not built (15, item 14).

**Clip check (Decided 2026-12-22).** Slice 4 has no clip-length check, because the reference had none and no bad clip has turned up in the deck.

---

## 9. Kanji info

**Decided**
- Appears on every generated card.
- Shows the meanings of each kanji in the word, for example 標 as "signpost, seal, mark". The purpose is to recall what a kanji stands for when it is hard to remember.
- Comes from a dataset, with no LLM-written text.
- Placement is inside Notes, under the part-of-speech labels, in its own `div` so a later script can split it out. A separate field is undecided because of section 5.3.
- Existing cards receive kanji info through the deck-wide add-on function (section 10).
- Example: 青春 shows 青 (blue) and 春 (spring), and the word means "youth".

**Source (Decided): KANJIDIC2, a local file.** The English JSON release from the JMdict-simplified project (version 3.6.2, dictDate 2026-12-07, 14.8 MB) holds 10,384 characters, and every one has an English meaning. Earlier drafts gave 13,108, which is the total number of characters in KANJIDIC2. License CC BY-SA 4.0, with attribution required. An entry has `literal`, `misc` (`grade`, `strokeCounts`, `frequency`, `jlptLevel` on the older four-level scale), and `readingMeaning.groups[]` with `readings` and `meanings` (each with `lang` and `value`). Meanings are listed with the main meaning first. A kanji missing from the file gets no line. The Jisho kanji page (a scrape) is not used.

**Format (Decided).**
- At most 3 meanings per kanji, one kanji per line, in the order the kanji appear in the word, after the part-of-speech line. 青春 shows `青: blue, green` and `春: springtime, spring (season)`.
- Kana is skipped, and a word with no kanji gets no block.
- Line width is a soft preference, and wrapping is acceptable. The kanji is bold or similarly styled so a wrapped line stays readable. The styling is settled as the inline markup of the Markup bullet below. For reference, with 3 meanings, 158 of the 2,136 jōyō kanji produce a line longer than 35 characters (両 and 条 are the longest), a count confirmed on 2026-12-13.
- **Markup (Decided 2026-12-13).** One `<div class="jido-kanji" style="margin-bottom:0.6em">`, each line `<b>KANJI</b>: meanings`, lines joined by `<br>`. A kanji that appears twice in a word has one line, at its first appearance. A kanji with no entry in KANJIDIC2 and no override (such as 々) has no line. The sample block was checked on the Anki preview on the PC (2026-12-13). **Open:** the phone check.

**Override file (Decided, optional).** A hand-edited text file with one line per kanji (`両: both, pair`) replaces KANJIDIC2's meanings for those kanji. **Decided 2026-12-13:** the file is `kanji_overrides.txt` at the root of the data folder (11.10). Override meanings show as written, with no cap. There are no comment lines. Only the half-width colon and comma are accepted, and a meaning cannot contain a comma. A format error in the file stops the start, and it names the file and the line number. Without the file, every kanji uses the first 3 KANJIDIC2 meanings. When a card shows an unhelpful line, Devonte adds an entry, restarts the container, finds the notes by searching the Expression field in Anki, selects them, and reruns the info function (section 10) on the selected notes, which replaces the block on those cards. The file is read at server start, so new cards use it after the container restarts.

**Mnemonics.** Devonte wants the meanings only. A mnemonic source stays optional and pluggable, with the license checked per dataset. Kodansha Kanji Learner's Course text is not bundled.

---

## 10. Anki add-on (Decided scope)

**Architecture (Decided 2026-11-27): thin client.** The add-on collects fields from the selected notes, sends them to the Jido server on Unraid, and writes the results back into the notes. The server runs the dictionary lookup, the checker, sentence generation, audio, kanji blocks, and recoloring, so one copy of the logic and the data serves the CLI and the add-on. The Anthropic and Azure keys stay in the server's `.env`. fugashi is a compiled extension, and the Anki documentation says such packages need a separate build for each platform that matches Anki's Python version, which rules out bundling the core. The server is reachable on the home network only. Devonte uses desktop Anki at home, and the generation actions need the internet for Anthropic and Azure anyway. Outside access stays a later decision, for example a long stay away from home. The add-on's Anki config holds the server's LAN address together with the note type mapping (6.5).

**Calls (Decided 2026-11-27).** Two stateless calls, matching the CLI, where resolution is interactive and generation overlaps it.
- **Resolve.** For one word the server returns the decisions needed: entry, reading, sense, duplicate, and pitch. The add-on shows each in a dialog.
- **Generate.** When a word's choices are made, the add-on sends that word's generate call at once, or as soon as fewer than `max_open_generate_calls` generate calls are open, with the resolved object, which carries the Expression in `user_input` (4.4). The server runs these in parallel up to `worker_count` (11.7) and returns the finished fields and the audio. **Decided 2026-11-30:** the audio travels in the response, one base64 string per file with its `jido-` file name, so no separate download endpoint exists. The add-on decodes each file and writes it into Anki's media folder after the final check, and the note receives the file name that Anki returns (section 8).

The server keeps no session between the calls. The duplicate check ignores the note being regenerated (4.6). The payload shapes are in section 4.4.

**Stored fields are sent raw (Decided 2026-12-23).** Every add-on call that sends a stored field sends it raw, as Anki stores it, and the server converts each field once, because the field-text function runs only once on a raw field (5.1).

**Summary dialog (Decided 2026-11-27).** Before writing, one non-modal dialog per run lists the notes selected, the notes refused with reasons, the notes whose Pitch Accent diagram will be cleared, and the notes whose sentence kept unknown words. The Anki browser stays usable while it is open, and a button beside each group opens those notes in a browser search. On confirm, the add-on runs the final check and the write inside one `CollectionOp`. Anki runs one operation at a time, so nothing else touches the collection between the check and the write. The check re-reads each note and compares the fields the action reads or writes with their contents when the note was first read. A note whose contents differ is skipped and listed as "changed during the run", so edits made while the dialog was open are never overwritten. The comparison replaces a modified-time check, because the time has a precision of one second and also changes when only a tag changes. **Decided 2026-11-30:** the progress window during generation and the summary dialog stay non-modal. After Confirm, the final check and the write run behind an application-modal progress window that blocks the rest of Anki, and the window closes when the write ends, before the log appears. The write uses the progress window that `CollectionOp` shows by default. Anki's source (checked 2026-11-30) sets that window application-modal and shows it after a short delay, about 600 ms unless the call asks for it sooner. Slice 9 verifies that it blocks interaction with the other Anki windows while the changes are applied, and if it does not, an own application-modal dialog replaces it (15, item 27). The build also confirms that the Browse editor has saved a note it has open before the final check reads it. After writing, the add-on shows a log with the groups of section 12 (cards updated, refused, no match found) and a group for notes that failed. The Failed group has the same button as the groups of the summary dialog: it opens those notes in a browser search, so Devonte can select them and run Recolor (item 7). The add-on reuses the function of the dialog's buttons, and no new function is added (Decided 2026-12-31). **Failed steps (Decided 2026-11-30):** when a step fails for a note (a server error, a timeout, a failed audio call), the add-on leaves the affected fields as they were and lists the note under "Failed" with the step. A failed step never blanks a field that already holds content. A sentence step in which no attempt returns both sentences (6.6) counts as a failed step, so the old sentence stays. An empty sentence audio also fails the sentence step, even when the reply holds a new sentence, and the old values of all three sentence fields stay. The expression audio is separate: when it is empty, the Audio field stays as it was and the sentence step does not fail (Decided 2026-12-31). A kept sentence with a highlight problem is written and listed with the notes whose sentence kept unknown words. Sentence, Sentence Meaning, and Sentence Audio are written together or not at all, so a new sentence never sits beside the old sentence's audio. No per-card preview of the new content is shown, and review happens in Anki. Undo through Edit → Undo is unverified (15, item 27).

**Build order (Decided 2026-11-27).** Slice 9 builds the actions in this order, and each one reuses the pieces of the earlier ones.
1. Skeleton and known-word sync (item 3): config loading, a menu entry, the server-off message, the `is_known` rule from the review log, and the upload. This also runs the check in 15, item 28.
2. Recolor (item 7): reading the selected notes, the summary dialog, the final check and write in one operation behind the modal write window, and the undo question (15, item 27).
3. Audio from the card's reading (item 6): the audio in the server's response and the write into Anki's media folder under the `jido-` names.
4. Sentence action (item 8): the checks, the generation call, and the group of notes whose diagram is cleared.
5. Info function (item 5) and the sentence check (item 9), which share the choice of deck or selection and the preview count.
6. Browser button (item 1): the resolve dialogs, the parallel generate calls, and the network calls off the main thread. It depends on the most unconfirmed Anki APIs (15, item 27), so it comes after the shared parts are in place. The old-note conversion (item 4) follows it.

**Configuration (Decided 2026-11-27).** The add-on reads Anki's own add-on config (Tools → Add-ons → Config) at startup.

```json
{
  "server_url": "http://<server LAN address>:<port>",
  "request_timeout_seconds": 120,
  "max_open_generate_calls": 10,
  "known_word_decks": ["<main vocab deck>"],
  "note_types": {
    "Jido Model": {
      "expression": "Expression",
      "meaning": "Meaning",
      "reading": "Reading",
      "sentence": "Sentence",
      "sentence_meaning": "Sentence Meaning",
      "pitch_accent": "Pitch Accent",
      "pitch_type": "Pitch Type",
      "audio": "Audio",
      "sentence_audio": "Sentence Audio",
      "notes": "Notes",
      "deciding_card": "Card 2"
    },
    "Japanese vocab": {
      "expression": "Expression",
      "meaning": "Meaning",
      "reading": "Reading",
      "sentence": "Sentence",
      "sentence_meaning": "Sentence Meaning",
      "pitch_accent": "Pitch Accent",
      "pitch_type": "Pitch Type",
      "audio": "Audio",
      "sentence_audio": "Sentence Audio",
      "notes": "Notes",
      "deciding_card": "Card 2"
    }
  }
}
```

- `server_url` holds the server's LAN address as one string. A fixed address or hostname keeps it valid between sessions.
- `request_timeout_seconds` is a starting value. One word takes about 7 s to generate and up to about 26 s with retries (6.14), plus audio. It is adjusted after real runs.
- `max_open_generate_calls` is the number of generate calls the add-on keeps open at once, default 10 (**Proposed**). It counts only the calls that generate a sentence or audio: `/generate` and, in slice 9, the sentence action and the call for audio from the reading. The question dialogs (`/resolve`), the sync, recolor, the kanji block and the sentence check are not counted, so the dialogs stay quick while words generate. The add-on reads the value from its own config, because the server's `worker_count` lives in `jido.toml`, which the add-on cannot read (Decided 2026-12-31).
- `known_word_decks` is a list. The known-word sync reads the notes of the configured note types that sit in these decks (6.5). Adding a deck later means adding a name. The info function asks for its deck each time, so this list does not limit it.
- `note_types` maps field names in Devonte's collection to the roles the actions use. It is internal to the add-on, and the server's card model (5.1) is unaffected. Each action reads or writes only the fields named here, so the Screenshot field on `Japanese vocab` stays untouched. `Jido Model` and `Japanese vocab` have the same structure and use the same field names.
- `deciding_card` names the card of the note that decides known status. It is a card of the note, and no field holds it. A note type with one card names that card.
- The exact note type names and the Card 2 template name are confirmed against the collection at build time (15, item 27).
- The mining deck is a later config entry. Its note type has a different structure, and it is outside version one (6.5).

**Dialogs and menus (Decided 2026-11-30).** The mockups were drawn in the design chat.
- **One window.** A run uses one question window that is reused for every question. Its contents change from word to word (entry, reading, sense, duplicate, pitch), and the window shows the word and a counter.
- **Highlight, then Enter.** A choice is highlighted first, and Enter accepts what is highlighted. Keys 1 to 9 highlight an option, and pressing the same key again removes the highlight. Options numbered 10 and above are chosen with the arrow keys, Space, or the mouse. There are no timers. `S` skips the word. The window also has a Skip button.
- **Single choice.** Every prompt takes one choice (4.3).
- **Pitch prompt.** A text field that takes a number from 0 to the mora count (4.3), with a Skip button. The prompt shows two links built from the card's Expression: `https://www.gavo.t.u-tokyo.ac.jp/ojad/search/index/word:<Expression>` (OJAD) and `https://bunpro.jp/vocabs/<Expression>` (Bunpro). The prompt appears only when Kanjium and its fallback have no data (7). Other dictionaries were considered, and Wiktionary was declined.
- **Duplicate prompt.** Shows the existing card's meaning. Enter means Skip.
- **Progress display.** A non-modal window that shows the count of words resolved and generated. Anki stays usable while it is open, and closing it does not stop the run.
- **Summary window and info window.** The summary window before writing is the one in this section's Summary dialog paragraph. The deck-wide info function (item 5) has its own window with the deck choice, the preview count, and a Run button.
- **Menu layout.** A "Jido" menu in the Anki Browse window holds the actions in this order: the browser button (item 1), Recolor sentences (item 7), Regenerate audio (item 6), Generate sentence and audio (item 8), Check sentences (item 9), and Add kanji meanings (item 5). "Sync known words now" (item 3) sits in the main window's Tools menu. The exact entry names are confirmed at build (15, item 27). The server calls are the same in any layout.

1. **Browser button.** For the selected notes, read the Expression field and regenerate every field as the CLI does. Overwrite means regenerate everything. Its main use is bringing notes that never went through the pipeline, such as the 352 old notes, up to date from the Expression alone (Decided 2026-11-28). The add-on sends the stored Expression raw to resolve, and the server converts it once with `jido.field_text.field_text` (5.1). **Decided 2026-12-18:** a note whose Expression is in kana for a word with a kanji spelling (an entry with no `uk` sense) gets no match, because the first lookup does not match such kana (4.2). The 19 such notes of the export, the うそをつく note among them (15, item 19), are edited by hand to their kanji form before the browser button regenerates them. Reading and sense questions go through the decision interface (the resolve call above). Multi-selection should work, since add-ons acting on several selected browser notes exist. Confirm the API when building. **Failed sentence step (Decided 2026-12-31).** When the sentence step fails, the other fields that the generate response holds are written, including Pitch Type and Pitch Accent, and the old Sentence, Sentence Meaning and Sentence Audio stay as they were. The old sentence keeps its old colors, because the server does not receive the old sentence and the add-on holds no color function. The note is listed as Failed. After the run, Devonte selects the notes listed as Failed and runs Recolor (item 7) on all of them. Recolor sets the sentence colors to match each note's current Pitch Type, so a note whose colors already match is left unchanged. A note whose call timed out has nothing written, so its colors normally match already and it is left unchanged too. Neither the log nor the summary dialog compares the old and the new Pitch Type, and the add-on holds no such rule. This differs from the sentence action (item 8), because there Pitch Type is stored on the note and drives the color, while the browser button regenerates the pitch fields from the dictionary.
2. **One-time cleanup of old notes (Decided 2026-11-27, no add-on code).** The Front field of the old-format notes needs cleaning once, so it is done with Anki's Find and Replace (Notes → Find and Replace, one field, regular expression ticked, selected notes only), and the add-on has no cleaning code. Devonte has 352 notes of the old type. The passes run on the Expression field after the note type change (the field is called Front before it). The notes are selected with the search `tag:old-note` (item 4, Decided 2027-01-01):
   1. Remove bracketed readings: find `\[[^\]]*\]`, replace with nothing.
   2. Remove parentheticals: find `（[^）]*）` and then `\([^)]*\)`, replace with nothing.
   3. Remove spaces: find a space and then a full-width space, replace with nothing. A space stored as `&nbsp;` in the HTML needs a test on a few notes first.
   4. Remove one trailing 。: find `。$`, replace with nothing.
   5. Refused by search and fixed by hand: `tag:old-note ("expression:*～*" or "expression:*〜*" or "expression:*＋*")` lists notes with grammar patterns or several items in one field. Dot ellipses are found the same way.

   The note type change, the cleanup, and the regeneration run in one sitting after a recent backup (item 4). Each pass is tried on three or four notes first, and Edit → Undo reverses a wrong pass. The regeneration does not lemmatize: a conjugated form (知っています, 結構です) goes to lookup as typed, and the no-match list catches it. The reading inside the brackets is discarded, because the reading prompt supplies it.

   **Numbers.** The export (2,387 notes) has no header row and no note type column. The 384 notes with no sentence were taken as the old-format notes, and the first column was taken as the Front field. Of the 384, 267 are clean and found in the local JMdict, 79 are found after cleaning, 21 are refused by pattern search (rule 5), and 17 have no match (勉強する and 電話する go through the suffix fallback, and 知っています, 結構です, 田中さん, and 三時間半 are examples of the rest). Devonte now has 352 old-type notes, and the regeneration log reports the current numbers. The parity test (14.4) confirms the field mapping on the real data.

   **Sentence brackets (done 2026-11-27).** Furigana brackets are not wanted in any Sentence field. In the export, 378 of 2,003 notes with a sentence had `[...]` groups, and 384 notes changed in total once the spaces before kanji were removed. Two Find and Replace passes on the Sentence field (`\[[^\]]*\]` replaced with nothing, then ` ([\p{Han}々])` replaced with `${1}`) cleaned all of them, and the browser search found no brackets afterwards. Jido has no bracket handling for sentences. The Reading field keeps its brackets.

   **Notes field wrap (Decided 2026-12-13).** A one-time Find and Replace pass wraps each existing Notes field in `<div class="jido-pos" style="margin-bottom:0.6em">…</div>` (5.1): find `(?s)^(.+)$` and replace with `<div class="jido-pos" style="margin-bottom:0.6em">${1}</div>`. The notes to change come from the search `Notes:_* -"Notes:re:jido-pos"`, which also excludes notes already wrapped.
3. **Known-word sync (Decided).** After desktop Anki finishes a sync (the `sync_did_finish` hook exists), the add-on uploads each note of the configured note types to the Jido server, using the config mapping from section 6.5. Each row carries the note ID, the note type, the Expression, Meaning and Reading fields as Anki stores them, unconverted, and an `is_known` flag that the add-on computes from the review log with the rule in 6.5. The server converts the fields once, the Expression and the Meaning with `jido.field_text.field_text` (5.1) and the Reading with `reading_to_kana` (6.5), and then replaces the whole `known_words` table with the snapshot (11.2). The conversion happens in one place because converting twice is unsafe: `&lt;b&gt;` becomes `<b>` the first time and is dropped the second time (Decided 2026-12-23). The first version uploads a full snapshot each sync (about 2,316 notes). A menu item, "Sync known words now", sends the snapshot without waiting for an Anki sync. When the server is off at upload time, the add-on shows a one-line message and nothing else breaks.
4. **Old cards (Decided 2026-11-27).** 352 notes use the old note type, with Front and Back fields. The conversion runs in one sitting after a backup:
   - Before the first change, Devonte makes a backup and checks that it restores (Decided 2026-11-30). File > Create Backup excludes media, and a .colpkg export with "include media" includes it. A restore loses every change made since the backup, so the test runs in a way that leaves the live collection alone, for example in a spare profile. The exact steps are checked at that time.
   - While the old notes still have the old note type, Devonte selects them all with a search on that note type's name and adds the tag `old-note`. A tag stays on a note when its type changes, so the later steps select the old notes with `tag:old-note`, apart from the newer Jido notes of the same type (Decided 2027-01-01).
   - Devonte changes the note type by hand (Change Note Type) to Jido Model. The old reverse card (English on the front) maps to the new Card 2 and keeps its scheduling. Review history belongs to the card and is expected to follow it. The Anki documentation says the scheduling is unaffected and does not mention review history, so one converted card is checked in Card Info (15, item 28).
   - The cleaning passes on the Expression field (item 2).
   - The browser button (item 1) regenerates every field of the notes selected with `tag:old-note`. A word with no dictionary entry goes to the no-match list, and Devonte fixes it by hand, for example by changing the Expression to a form JMdict has (興味がある to 興味).
   - "Sync known words now" (the Tools menu entry of item 3) runs after the regeneration, so the mirror holds the regenerated notes with their Readings and their words count as known from then on (6.5, Decided 2027-01-01). Each sync replaces the whole mirror, so an earlier sync does no harm.
   - A word that exists as a newer card raises the duplicate prompt (4.6), which defaults to skip, and Devonte deletes the old note afterward. Anki's Find Duplicates on the Expression field covers differences in expression or reading.
   - The old Card 2 history makes the old words known (6.5). Words Devonte wants to relearn are reset afterwards with his usual options and stay in the known set.

   A check on 39 notes with a blank Pitch Type (2026-11-27), mostly old words: the lookup of 4.2 finds an entry for 25 and none for 14 (そうですか, 週間前, 薬を飲む, 熱がある, 興味がある, せきが出る, 連れて帰る, 方がいいです, and others). Devonte handles those 14 himself, as in any bulk run.
5. **Deck-wide info function (Decided).** A command applies an info block to every note of a chosen deck or to the notes selected in the browser (Decided 2026-11-27), so existing cards gain the block retroactively. It replaces the block's `div` when present and adds it otherwise, so a second run changes nothing, and it changes only the Notes field (Decided 2026-11-28). The function writes its own `div` and changes no other content in Notes, so it carries no spacing logic: each block carries its own bottom margin (5.1, Decided 2026-12-13). It shows a preview count before writing. The data comes from the server (Decided 2026-11-27): the add-on sends the stored Expressions of the chosen notes raw, and the server converts each one once with `jido.field_text.field_text` (5.1) and returns each block, using the KANJIDIC2 file and the override file (9) that live there, so the data has one location. The function is generic: each kind of info is a named block with a data source and a block definition. Kanji meanings (section 9) is the first block. A JLPT level shown as a note would be a second block that needs a data source and a definition, with no new function or button. The target field is a config entry per note type, so the same command can serve the mining deck later: a note type with no Notes field names another field, or the add-on adds one with `add_field`. Both `Jido Model` and `Japanese vocab` have a Notes field, so the first version needs no `add_field`. The mining deck is outside version one (6.5).

6. **Regenerate audio from the card's reading (Decided).** A second browser action for the selected notes. For each note the add-on sends the stored Expression and the stored Reading, both raw. The server converts the Expression with `jido.field_text.field_text` (5.1) and the Reading with `reading_to_kana` (6.5), and synthesizes the Expression wrapped in `<sub alias="reading">`. The add-on replaces the Audio field (Decided 2026-12-23). It repairs a mispronounced card in one click, with no list to maintain. Kept on 2026-11-28: HyperTTS can do the same job, and this action spares changing the Expression to kana and back. Switching the expression call to SSML requires XML escaping of the text and handling of HTTP 400 responses (section 8). The add-on saves the new recording with `col.media.write_data` after the final check and puts the file name that Anki returns into the Audio field (section 8). A repaired card gets a new file name, and the old file stays unused until Check Media removes it. Media files fall outside Undo. Slice 9 confirms that Anki and AnkiMobile play the new audio after a sync, and if one does not, the file name will include the alias (15, item 27).

7. **Recolor sentences from the Pitch Type field (Decided 2026-11-27).** A third browser action for the selected notes. For each note it reads Pitch Type and sets the color in the sentence spans of Sentence and Sentence Meaning to match, using the function in 6.9, with no regeneration. After Devonte changes a card's pitch number, one click recolors it, which replaces the manual highlighting. The server runs the color function. The action changes the sentence colors only. The Pitch Accent diagram stays as it is, because Pitch Type does not record where a nakadaka drop falls, so the diagram cannot be rebuilt from it. **Check (Decided 2026-12-31).** A note whose Pitch Type is not a single digit from 0 to 4, a blank included, is refused, because the color function (6.9) accepts only 0 to 4, and counting a blank as 0 would recolor a hand-colored sentence as type 0. The refused note is left unchanged and listed with its reason in the refused group of the summary dialog. The server runs this check on the stored value and returns the reason, as it does for the checks of the sentence action (item 8), which keeps its own rule that a blank counts as 0.

8. **Generate sentence and audio from the card's fields (Decided).** A browser action for the selected notes that starts from the fields already on the note, with no dictionary lookup and no prompts. The add-on sends Expression, Meaning, Reading, and Pitch Type as stored, and the server converts once: Expression and Meaning with `jido.field_text.field_text` (5.1), and Reading with `reading_to_kana` (6.5). The add-on also sends one value per note, whether the Audio field is empty after trimming. The server makes the expression audio only when the value says empty, and it never receives the content of the Audio field (Decided 2026-12-23). It runs the generation loop (6.6) with the Expression as the target and the Meaning as the sense, synthesizes the sentence audio, synthesizes the expression audio from the Reading with `<sub alias>` (item 6) when the Audio field is empty, and sets the span color from Pitch Type (6.9). It works on several selected notes. Its routine use is regenerating the sentence of an existing card (Decided 2026-11-28). It is also the route for words with no dictionary entry: Devonte builds the note by hand with Expression, Meaning, Reading, and the pitch fields, then clicks one button. Item 1 regenerates the whole card from the Expression with prompts, and this item fills only the generated fields from fields that already exist. **Checks (Decided 2026-11-27).** A note is refused, left unchanged, and listed with its reason when Expression is empty, Meaning is empty, Reading is empty, Reading contains a character other than hiragana, katakana, or ー after the 6.5 conversion, or Pitch Type is neither blank nor a single digit from 0 to 4. The server runs these checks on the converted values and returns the refusal reason of each refused note. The add-on lists the refused notes with those reasons in the summary dialog and holds no copy of the rules (Decided 2026-12-23). When the server refuses the whole request with the 422 of 6.7 because the deck has no known word, the add-on shows the server's message in its one-line message window, the same window as the server-off message (item 3), writes nothing, and lists no note (Decided 2027-01-02). A blank Pitch Type counts as 0, and the action writes 0 into the field. When the final Pitch Type is 0 the action also clears the Pitch Accent field, because every Jido-made card with type 0 has an empty diagram (7), and the summary dialog lists those notes as their own group. Notes with type 1 to 4 keep their diagram. When the sentence step fails, Pitch Type and Pitch Accent stay as they were: the step that sets a blank Pitch Type to 0 and clears the diagram for type 0 runs only when the sentence step succeeds (Decided 2026-12-31). The action replaces Sentence, Sentence Meaning, and Sentence Audio, writes Audio only when the field is empty (Decided 2026-11-28), and leaves every other field alone. The server runs the generation and the audio.

9. **Check sentences for unknown words (Decided 2026-12-02).** A browser action for the selected notes or for a chosen deck, like the info function (item 5), with the same preview count before it runs. For each note the add-on sends the Expression, the Reading, and the Sentence to the server as stored. The server converts each once, the Expression with `jido.field_text.field_text` (5.1) and the Reading with `reading_to_kana` (6.5), strips the HTML tags from the Sentence, and runs the same checker and the same allowed-vocabulary builder that generation uses (6.5, 6.6), so the scan has no rule set of its own and `avoid_words.txt` applies. The allowed vocabulary is the generation sources without the import-file tier: the deck's known words, the recent words of the last `window_days` days, and `extra_known_words.txt`. A `window_days` of 0 gives strict mode. The note's own Expression is exempt. The server returns the unknown words of each sentence. The add-on tags every note that has at least one with `jido-unknown-words` (**Proposed** tag name) and changes nothing else. A second run removes the tag from a note that now passes and adds it to a note that fails, so the tag shows the latest scan. A note with an empty Sentence is skipped and listed. When the server refuses the whole request with the 422 of 6.7 because the deck has no known word, the add-on shows the server's message in its one-line message window, the same window as the server-off message (item 3), writes nothing, and lists no note (Decided 2027-01-02). A report window lists the unknown words by the number of sentences each affects, as plain text that can be copied into `extra_known_words.txt` (15, item 16), and a button opens the tagged notes in a browser search. Devonte then selects them and runs the sentence action (item 8). On the 2,003 sentences of the export, the prototype checker passed 69.0% (6.6), so a first scan is expected to flag a few hundred notes. That figure predates the katakana rule and the extra-known list, so the real count will be lower. The recent words come from `generation_attempts`, which holds only cards the rebuild generated, so recent cards from the old Jido are not in the window, and the first scan flags them when their sentences use each other's words and the cards have not reached review. Devonte reviews the flagged notes and decides which sentences to regenerate (**Decided 2026-12-02**). The action builds after the checker (slice 7).

**Deck mirror and stored fields (slice 9).** The sync stores the Expression and the Meaning of a deck note as field text (item 3), so the duplicate check compares both as the deck mirror gives them and unescapes nothing (5.1, slice 6a). Slice 9 lists stored readings that disagree with the dictionary, and handles the `<!-- user_accent_start -->` and `<!-- user_accent_end -->` comments that wrap stored diagrams (7).

Facts that shape the design:
- Add-ons run only in desktop Anki. Phone reviews reach the add-on after the desktop syncs. A stale mirror lacks the words added since the last sync and still holds the words suspended or deleted since. The effect is small: a sentence may use a word that was put on hold, and a deleted word still raises the duplicate prompt until the next sync. Cards added on the phone appear after the next desktop sync, and the CLI start line shows the time of the last sync (11.2).
- Anki 2.1.57 and later include a self-hosted sync server. Hosting one on Unraid would let Jido read the collection without the desktop. **Open, optional, later.** The add-on route comes first.
- Development uses a Python virtual environment with the `anki` package.

---

## 11. Database and API

### 11.1 Jobs

1. **Deck mirror.** Known words and duplicate detection, because CLI and web clients cannot read Anki.
2. **Generation log.** One row per sentence attempt, for measuring unknown-word rates, tuning the prompt, and the recent-words window (6.5).

Settings are not stored in the database. They live in `jido.toml` (11.7).

**Dropped: saved choices.** The reference stored reading, sense, and manual pitch choices so repeat runs skipped prompts. Devonte chooses reading and sense on every run regardless, repeats words only after a crash, and a repeated word is caught by the duplicate check (4.6). The sentences and audio the reference saved are not needed for a single user, and expression audio files keep their hash names on disk (11.3).

### 11.2 Tables (Decided 2026-11-27)

The database has two tables. The reference's `expressions`, `meanings`, and `sentences` tables are dropped (11.1, 11.3). Dropped in this design: a `settings` table (the last sync time is `MAX(updated_at)` over `known_words` and shows in the CLI start line (13.1), so it needs no stored value, and the guard in 6.7 counts the rows with `is_known` 1), an `attempt_unknown_words` table (a JSON column does the same job), a known-since date, and a run ID (the log file prints per-run numbers, and a date range or the prompt version gives the same grouping across runs).

**Timestamps (Decided 2026-11-28).** Timestamps are stored as UTC Unix seconds, as in Maika. Times shown in the logs use the `timezone` setting (11.7). The examples below show them as dates for reading.

**known_words.** The deck mirror. One row per note of the configured note types, in any state. Until the first sync from the add-on, the rows of the import script hold every note of the export (6.7, Decided 2027-01-02). The add-on uploads a full snapshot after each Anki sync, and the server replaces its copy. **Decided 2026-11-30:** the replace (delete all rows, insert the snapshot) is one transaction, so an interrupted or failed upload leaves the previous copy in place, and the server rejects an empty snapshot. Every row of a snapshot carries the same `updated_at`, so the time of the last successful sync is `MAX(updated_at)`. The CLI start line shows it (13.1), and no table holds it.

| Column | Content |
|---|---|
| note_id | Anki note ID, the row key. It stays the same when the note is edited in Anki. |
| note_type | `Jido Model` or `Japanese vocab`. Until the first sync from the add-on, the rows of the import script can also have the old note type (6.7). |
| expression | The word as on the card, as field text (5.1) |
| reading | Plain kana, converted from the bracket format (6.5). The duplicate check compares the stored reading exactly, and the checker compares a hiragana copy that the vocabulary builder makes (6.5). |
| meaning | The Meaning field text (5.1). The duplicate check uses it (4.6). |
| is_known | 1 when Card 2 has ever reached review and is not suspended, set by the add-on (6.5). Otherwise 0. |
| updated_at | The sync that last wrote the row |

An example (the values are illustrative):

```
note_id        note_type       expression  reading   meaning              is_known  updated_at
1704067200000  Jido Model      食べる      たべる    to eat; to live on   1         2026-11-20
1731002400000  Jido Model      登山        とざん    mountain climbing    0         2026-11-20
1698500000000  Japanese vocab  本棚        ほんだな  bookshelf            1         2026-11-20
```

The known list for the prompt and the checker is the rows with `is_known` of 1. Duplicate detection reads every row. A new card that has not reached review and a suspended card both have `is_known` of 0 and stay in the table.

**generation_attempts.** One row for every reply the model returns, including rejected and invalid ones, and one row for a call that returns no reply. The worker thread writes a word's rows on its own connection after the card's audio steps. There is one accepted exception to the one-row rule: an `OSError` from `write_audio` ends the run before the row of that word is written (Decided 2026-12-23). Regenerating a card adds rows and keeps the earlier ones, because the log is a history (**Decided 2026-11-30**).

| Column | Content |
|---|---|
| id | Row key |
| word | The target word of the attempt (generation input) |
| reading | The reading chosen for the card (generation input) |
| meaning | The sense glosses sent to the model (generation input) |
| attempt_number | 1 to 4 |
| japanese, english | The full sentence with its spans, as the model wrote it and not recolored. The card fields hold the recolored text (6.9). Both are empty when the reply held no sentence or the call returned no reply. |
| unknown_words | JSON list of the words the checker rejected. NULL when the attempt was not checked (slice 6 rows) and `[]` when it passed. "Which words cause the most retries" is a query over this column with SQLite's `json_each`. |
| kept | 1 for the attempt that went onto the card, 0 for the others. When the retries run out, the kept attempt is chosen by the order in 6.6 (valid structure first, then the fewest unknown words), and its unknown words and problem stay in their columns. A card with no sentence keeps the last attempt, whose `japanese` and `english` are empty, so every created card has one kept row and contributes its target to the window. |
| problem | Nullable. A short code for a structural failure of the reply or a failed call: `invalid_json`, `missing_field`, `no_span`, or `api_error` (the call returned no reply after the SDK's retries; `japanese` and `english` are empty). An empty or whitespace-only sentence counts as `missing_field`. `invalid_json` also covers a sentence that cannot be encoded as UTF-8 (a lone surrogate in the model's JSON). Empty when the structure passed. In the slice 7 loop the `api_error` row carries the number of the failed attempt, with `kept` 0 when an earlier attempt is kept and `kept` 1 when no attempt returned both sentences (6.6). |
| prompt_version, model, jmdict_version | For comparing results across prompt, model, and dictionary changes. `prompt_version` comes from `PROMPT_VERSION` (6.13). `jmdict_version` holds the version and the dictDate, for example `3.6.2 (2026-11-23)`, written by the one function that also formats the log header (12.2). |
| created_at | The window in 6.5 takes the distinct `word` and `reading` pairs of `kept` rows created within the last N days |

An example (illustrative):

```
id 4022   word 目指す   reading めざす   meaning to aim at; to aim for
attempt_number 2
japanese  私は日本語の先生を<span ...>目指して</span>います。
english   I am <span ...>aiming</span> to become a Japanese teacher.
unknown_words []
kept 1   prompt_version v4   model claude-sonnet-5-5   jmdict_version 3.6.2 (2026-11-23)
created_at 2026-11-27 23:14:09
```

**Slice 6 rows and the schema (Decided 2026-12-23).** Slice 6a makes one attempt per word and has no vocabulary checker (14.3), so each of its rows has `attempt_number` 1, `kept` 1 and `unknown_words` NULL. Slice 7 writes the retries and the unknown-word lists. An `anthropic.APIError` that remains after the SDK's retries (6.14) writes a kept row with empty `japanese` and `english`, `unknown_words` NULL, `attempt_number` 1 and the problem `api_error` (Decided 2026-12-23). The card is still made with empty sentence fields, and the kept row adds the card's target to the recent-words window as every created card does. The schema uses CHECK constraints for `kept` (0 or 1) and for `problem` (NULL or one of the four codes), stores timestamps as INTEGER Unix seconds, and makes `note_id` the INTEGER PRIMARY KEY of `known_words`.

### 11.3 Sentence cache (Decided: none)

Jido has no sentence cache. A sentence fits the known set at one point in time, and the Anki card is the stored copy of the sentence. A repeated word is caught by the duplicate check (4.6). Generated attempts stay in `generation_attempts` for tuning the prompt and for the recent-words window (6.5). Nothing reads them back to reuse a sentence. Expression audio files stay on disk under their hash names (11.6).

### 11.4 Engine and hosting (Decided)

SQLite, on the home server (Unraid, reached on the home network by its LAN address; outside access is not set up and is a later decision). A 20,000-row known-word table is well within SQLite's range. The writers are the sync and up to `worker_count` generation workers, which each insert attempt rows, and the server and the CLI are separate processes on the same file (11.8). The database runs in WAL mode with foreign keys on, which allows one writer at a time and queues the others. **Decided 2026-11-30:** each thread opens its own connection, every connection sets an explicit busy timeout of 5 seconds, and each write is one short transaction: one word's attempt rows (one row in slice 6a, at most four with the default retries in slice 7), or one snapshot. At 10 workers each worker writes about once per 6 seconds, so waits stay short. On Unraid the database sits on the `/mnt/user` path (11.10), and no lock error appeared in the slice 6b checks (14.3). If one appears, the fallback is to map `/mnt/cache/appdata/jido-data` instead.

### 11.5 API

The reference's `/data` endpoints (GET, POST, PATCH) are dropped with saved choices. Slice 6b builds three endpoints: the known-word sync at `/known-words` (path Proposed), `/resolve`, and `/generate` (per word). The remaining add-on calls of section 10 (recolor, audio from the reading, the sentence action, the kanji block, and the sentence check) are built in slice 9 with their add-on actions. The checker runs inside the server and the CLI reads the database directly, so nothing calls a recent-words route, and none is built (Decided 2026-12-31). The routes that take stored fields convert their input once, each at its own entry: the known-word sync at `/known-words` (Expression, Meaning, Reading), `/resolve` (`word`), the sentence action (Expression, Meaning, Reading), audio from the reading (Expression, Reading), the kanji block (Expression), and the sentence check (Expression, Reading, and the tag stripping of the Sentence). Recolor takes the stored Sentence, Sentence Meaning and Pitch Type and converts none of them, because it changes only the span colors and its output goes back into the fields (Decided 2026-12-23). Attempt rows are written by the worker threads of the process that runs the pool, so no endpoint takes log writes (Decided 2026-12-23). The payloads of resolve and generate are in 4.4.

**Statuses (Decided 2026-12-31).** Every route answers 422 for an invalid body. `/known-words` also answers 422 for an empty snapshot and for a repeated `note_id`, `/resolve` for invalid choices (`InvalidChoicesError`), and `/generate` for an unknown entry or a failed check (`InvalidCardInputError`, 4.4). Every route that runs the checker (`/generate`, and from slice 9 the sentence action and the sentence check) also answers 422 with a string `detail` when the deck has no known word (6.7, Decided 2027-01-02). A refused snapshot leaves the previous copy in place (11.2). Any other exception gives 500. In the sync, examples are a `note_id` too large for SQLite (`OverflowError`) and a text that cannot be encoded as UTF-8 (`UnicodeEncodeError`).

The request models are strict: the known-word row, the sync request, the resolve request and the generate request refuse an unknown key and a value of the wrong type with 422, before any call that costs money. The add-on therefore sends `is_known` as `true` or `false`, and `manual_downstep` as an integer or `null`. An absent `manual_downstep` reads as `null` (Decided 2026-12-31).

A 422 has one of two forms, and the add-on handles both. When the route itself refuses the request, `detail` is a string with the message. When the body is not valid JSON or does not fit the request model, `detail` is a list of error objects, FastAPI's default shape. The keys and values inside `choices` are checked by the resolver's code and not by the request model, so an unknown key there gives the string form. A 500 response has the plain-text body `Internal Server Error`, so the add-on does not parse a 500 body as JSON.

**Pool and timeout (Decided 2026-12-31).** One `CardPool` lives as long as the server, so parallel `/generate` calls run at most `worker_count` words at once, and the others wait in its queue. The server sets no request timeout. The add-on's `request_timeout_seconds` includes the time a request waits in the queue (10).

**Vocabulary for each request (Decided 2027-01-01).** Each `/generate` request reads the deck's known words and the recent words from the database. From them and from the files loaded at startup it builds the two prompt blocks (6.8) and the checker lists, and it passes the resulting `Deps` with its `submit` call. The work runs off the event loop. The code task measures the build time with 100 simultaneous requests. A cache keyed on the time of the last sync is added only if the measurement requires it.

**Shared secret (lower priority, Decided 2026-11-27).** The server is reachable on the home network only, and any device there could call an endpoint that spends Anthropic and Azure money. A shared secret on the endpoints is added in slice 9, when the add-on can send it, and a spend limit is set in the Anthropic Console before then (Decided 2026-12-31). Outside access, if it is ever set up, makes the secret required.

### 11.6 Audio storage and cost

Audio files sit beside the database on the home server, so cache hits work inside the home network. Anthropic and Azure usage is billed to Devonte.

### 11.7 Configuration file (Decided 2026-11-27)

Settings live in `jido.toml`, a hand-edited file next to `known_grammar.txt`, `extra_known_words.txt`, `checker_stems.txt`, `avoid_words.txt`, and the kanji override file. Devonte opens it, changes a value, saves, and runs the program. A value is read when the program starts, so on the server an edit takes effect after the container restarts. Each setting is built in the slice that first needs it.

```toml
# jido.toml

# Decided
window_days      = 14    # recent-words window (6.5)
sentence_retries = 3     # retries after the first attempt (6.6)
worker_count     = 10    # parallel generation (6.14)
continue_every   = 25    # "keep going?" prompt in file import (4.1)
deck_name        = "日本語：単語"   # default deck name in the .apkg (13.1)
input_delimiter  = "\n"   # how a word file is split (4.1)
kanji_meanings   = 3     # meanings per kanji (9)

# Starting values, adjusted after real runs
audio_retries            = 3
audio_first_wait_seconds = 1   # doubles on each retry (8)

# Selectable
model      = "claude-sonnet-5-5"
max_tokens = 2500
voice      = "ja-JP-NanamiNeural"
timezone   = "America/Los_Angeles"   # time zone for times shown in logs (11.2)
```

`sentence_retries` has this name to keep it apart from the audio retries and the 429 retries. API keys and the Azure endpoint stay in `.env`. The add-on's note type and deck mapping stays in Anki's own add-on config (6.5), because the add-on runs inside Anki and cannot read this file. The data folder is found through the environment variable `JIDO_DATA_DIR` (11.10), and `jido.toml` lives inside it, so the file has no `data_dir` setting.

**Data file names (Decided 2026-12-12).** The data files in `dictionaries/` (11.10) get stable names, `jmdict.json`, `kanjidic2.json`, `furigana.json` and `accents.txt`, and the program reads the version and dictDate of JMdict and KANJIDIC2 from each file's header. The names apply from slice 6b. The server reads only these names, with no fallback to the old names. The files are moved as well as renamed: `jmdict.json`, `kanjidic2.json`, `furigana.json` and `accents.txt` all go in `data/dictionaries/`. `accents.txt` keeps its name and only moves, and no other file in the data folder moves or changes its name. The scripts and tests that read the old names or the old folder (the top level of `data/`) change to the new names and folder in the same branch, and Devonte moves and renames the files on his PC once, after that task (Decided 2026-12-31).

**`deck_name` (Decided 2026-12-22).** Slice 5 adds `deck_name` to `Settings` with the default `日本語：単語` (14.3). The default is the constant `DEFAULT_DECK_NAME`, written with the full-width colon U+FF1A, and the value follows the `voice` rule: a non-empty string, with a blank string such as `"  "` kept as written. The loader checks it first, because it comes first of the built settings in the block above.

**Settings of slice 6a (Decided 2026-12-23).** Slice 6a adds five settings to `Settings`, with the defaults of the block above:
- `worker_count`: an integer of 1 or more, the number of generation workers (6.14).
- `model`: a non-empty string, following the `voice` rule.
- `max_tokens`: an integer of 1 or more.
- `timezone`: a valid `zoneinfo` time zone name, used for the times shown in the logs (11.2).
- `window_days`: an integer of 0 or more. It feeds the "Window: N days" line of the summary header (12.2), and slice 7 reads it for the recent-words window (6.5).

A bool is refused for the integer settings, as for `kanji_meanings` and `audio_retries`. `sentence_retries` waits for slice 7.

### 11.8 Deployment (Decided 2026-11-28)

The server runs as a Docker container on the Unraid machine, which is reached on the home network. Devonte has not built a container before, and he learns the steps as the build proceeds.

- **One image, two entry points.** The image holds the server and the CLI, with Python, the libraries, and fugashi with UniDic. The server container runs 24/7 and answers the add-on, as the current FastAPI backend does. To import a chapter, Devonte opens the container's console from Unraid's Docker tab, or runs `docker exec -it`, and starts the CLI inside it. He runs the CLI on the Unraid server today, so the workflow stays the same. The CLI and the server share the data folder and the database.
- **Build.** In Unraid's terminal, `git clone` the repository into `appdata` and run `docker build`. Then add the container in the Docker tab with the image name, the port, the folder mapping, and the API keys as settings. The Docker Compose plugin is not needed for one container.
- **Update.** Run `git pull` and `docker build`, then recreate the container. A later option is to have GitHub build the image and have Unraid pull it, added if the manual update becomes tedious.
- **Data folder.** One folder on the array is mapped into the container and holds everything the user owns. The layout is in 11.10. The new folder's name differs from the existing `appdata/jido` of the current backend, which stays untouched as an archive. Devonte opens `input` and `exports` over the network share and imports the `.apkg` into Anki. The data folder must be owned by `99:100` (`chown -R 99:100` on the folder), because the container runs as that user. A missing data folder, a missing file in `dictionaries/`, a missing `known_grammar.txt` or a missing key or endpoint variable stops the start, and the error names what is missing. A missing `jido.toml` gives the default settings, `kanji_overrides.txt` is optional, and so are `extra_known_words.txt`, `checker_stems.txt` and `avoid_words.txt` (6.5, Decided 2027-01-01), and the server creates the `audio/` folder and the database.
- **Outside the folder (Proposed).** The code, the card templates, and the system prompt come from the repository and the image. UniDic is installed in the image. The API keys sit in the container's settings, which Unraid keeps on its flash drive. `.env` serves local development.
- **Processes and memory (Decided 2026-12-31).** The server starts with one uvicorn worker process, because each process loads its own copy of the data files (about 1.25 GB at the peak) and has its own pool. The slice 8 CLI is a second process, so both together need about 2.5 GB.
- **User and port (Decided 2026-12-31).** The container runs as user `99:100`, set through Extra Parameters (`--user 99:100`), so its files can be edited over the network share. The port is 8420.
- **Image (built in slice 6b).** The base image is `python:3.12-slim-trixie` (Python 3.12 on Debian trixie), with the system packages `libasound2t64` for the Azure SDK and `tzdata` for the `timezone` setting. UniDic 1.1.0 (775 MB) is downloaded inside the image before the code layers, so a code change does not download it again. The UniDic version is pinned in two places, `unidic==1.1.0` in the `dependencies` of `pyproject.toml` and `unidic==1.1.0` in the `pip install` line of the `Dockerfile`, and the cache key `unidic-3.1.0+2021-08-31-${{ runner.os }}` in `.github/workflows/ci.yml` is a third place that changes together with them. The part of the key that changes is the dictionary version, `3.1.0+2021-08-31`. The package is installed with `pip install -e .`, because `migrations/` sits outside the package. The Dockerfile sets `JIDO_DATA_DIR=/data` (11.10) and starts one uvicorn worker on port 8420 through the factory `jido.server.app:create_started_app`, a function with no arguments that builds the real parts, while `create_app` takes ready-made parts, so tests can pass fakes. `pyproject.toml` names no README or license file.
- **Old backend.** The new server replaces the current FastAPI backend and its database. The old database file is copied somewhere safe before the old container is removed, since the new design drops the old tables.

### 11.9 Backups and migrations (Decided 2026-11-28)

**Backups.** The Appdata Backup plugin on Unraid backs up each container's appdata in its own archive. Devonte's schedule is daily at 5 a.m., with the last 14 days kept. The plugin stops a container for its backup, so the Jido server is offline for a short time then, and the add-on shows its one-line server-off message (10, item 3). The plugin also saves each container's config. Once the Jido container maps the data folder, the plugin includes the whole folder. A folder with no container, such as the old backend's `appdata/jido`, goes in through the plugin's extra-files option. The plugin keeps a log, and Devonte checks it after the first scheduled backup of the Jido container. Occasional failed backups (tar verification) appear on other containers.

| Data | If lost |
|---|---|
| Dictionary data | Downloaded again |
| `known_words` table | Rebuilt by the next Anki sync |
| Audio files | Anki holds its own copies |
| Hand-edited files and `jido.toml` | Rebuilt by hand |
| `generation_attempts` table | Lost. It feeds the recent-words window (6.5) and the retry statistics. |

Backing up the whole folder covers all of these.

**Migrations.** Migrations are numbered SQL files in `migrations/` (`001_create_tables.sql`, `002_add_column.sql`). The version number lives in the database's own header (`PRAGMA user_version`), so no extra table exists. The server runs the migrations at start (Decided 2026-12-31): it reads the number, applies each newer script in order, and updates the number. Before applying a script, the server backs up the database with `sqlite3.Connection.backup`. A plain file copy of a live database is never used, because WAL mode keeps recent writes in a separate file. No migration library is used, since the schema has two tables.

The backup goes in the data folder next to the database, one file per script, for example `jido.db.before-2.bak`. A new database leaves a small `jido.db.before-1.bak`. Appdata Backup includes these files with the rest of the folder (Decided 2026-12-31).

---

### 11.10 Folder layout (Decided 2026-11-29; locations Proposed)

Two separate layouts: the repository (the code, on GitHub) and the data folder (the user's files, on Unraid). They follow the usual Python conventions.

**Repository.** The code sits under `src/`. Claude Code proposed the layout below in slice 1 (task 1), and Devonte approved it on 2026-12-02. Compared with the earlier sketch, the duplicate check moves to `resolution/` because it reads the deck, and the decision interface, the summary and log builders, and the generation pipeline each have a place. Module names inside a package can still change with Devonte's approval (section 2).

```
jido/
├── .github/workflows/ci.yml     ruff and pytest on every pull request
├── .claude/
│   ├── settings.json            hook, permission rules, attribution (14.7)
│   └── hooks/stop_checks.py     the Stop hook script (14.7)
├── docs/
│   └── jido-design.md
├── migrations/                  numbered SQL files
├── scripts/
│   ├── cut_jmdict_extract.py    cuts the pinned test extract (slice 1)
│   ├── compare_pitch_with_deck.py  compares pitch with the deck export (slice 2)
│   ├── parity_check.py          parity test on the real deck, 14.4 (slice 1)
│   ├── seed_known_grammar.py    (slice 3)
│   ├── save_api_replies.py      saves real API replies as fixtures (slice 3)
│   ├── save_audio_clips.py      saves real Azure clips as fixtures (slice 4)
│   ├── make_sample_apkg.py      writes a sample .apkg from a saved card for the import check (slice 5)
│   ├── import_known_words.py    fills the deck mirror from the Anki export, 6.7 (slice 7)
│   └── pass_rate_check.py       compares the first-attempt pass rate with v4, run by hand (slice 7)
├── src/
│   └── jido/
│       ├── settings.py          jido.toml loader (slice 1)
│       ├── kana.py              hiragana and katakana conversion (slice 1)
│       ├── field_text.py        field text of a stored Anki field, 5.1 (slice 6a)
│       ├── lookup/              jmdict, index, matching, readings, ordering,
│       │                        suffix, chain (slice 1)
│       ├── resolution/          decisions, driver, resolver, duplicates (slice 1);
│       │                        deck_mirror (slice 6a)
│       ├── cards/               furigana, pitch, pitch_diagram, kanji, notes,
│       │                        card_data (slice 2); assembly (slice 6a)
│       ├── sentences/           grammar, prompt, call, reply, color, tokens (slice 3);
│       │                        checker, vocabulary, loop (slice 7)
│       ├── prompts/             system_prompt.txt (slice 3)
│       ├── audio/               names, synthesis, files (slice 4)
│       ├── export/              template_files, model, package (slice 5)
│       ├── templates/           card1_front.html, card1_back.html,
│       │                        card2_front.html, card2_back.html,
│       │                        model_css.txt (slice 5)
│       ├── db/                  connection, migrate, known_words,
│       │                        generation_attempts (slice 6a)
│       ├── runlog/              records, detailed, summary, write (slice 6a)
│       ├── pipeline.py          per-word generation and worker pool (slice 6a)
│       ├── startup.py           loads the data files and builds Deps, reused
│       │                        by the slice 8 CLI (slice 6b)
│       ├── server/              app, routes, schemas (slice 6b)
│       └── cli/                 main, session, screen, answers (slice 8)
├── addon/                       the Anki add-on, a thin client (10) (planned)
├── tests/
│   ├── unit/                    mirrors the packages under src/jido/
│   ├── db/                      connection, migrations, schema, repositories (slice 6a)
│   ├── integration/
│   ├── live/                    tests that call Anthropic or Azure, run by hand
│   ├── support/                 helpers such as the scripted answerer and the API fakes
│   ├── fixtures/                saved API replies, saved audio clips, pinned JMdict
│   │                            extract with its EDRDG attribution note
│   └── conftest.py
├── Dockerfile
├── .dockerignore
├── pyproject.toml
├── CLAUDE.md
├── README.md                    (planned)
├── LICENSE                      (planned)
├── .env.example                 key names with no values
└── .gitignore
```

The `addon/` folder sits in the same repository and has its own code, because Anki runs it and it cannot import the server's modules.

**Data folder.**

```
jido-data/
├── jido.toml
├── known_grammar.txt
├── extra_known_words.txt        optional
├── checker_stems.txt            optional
├── avoid_words.txt              optional
├── kanji_overrides.txt          optional
├── dictionaries/                jmdict.json, kanjidic2.json, accents.txt,
│                                furigana.json (names: 11.7)
├── jido.db
├── jido.db.before-*.bak         backups made before a migration (11.9)
├── audio/                       jido-*.mp3
├── input/                       word files placed by the user
└── exports/                     .apkg files and import logs
```

The code that runs the batch creates the `audio/` folder when it is missing. `write_audio` does not create it.

Startup reads each file once: `jido.toml`, the four data files in `dictionaries/` (`jmdict.json`, `furigana.json`, `accents.txt` and `kanjidic2.json`), `kanji_overrides.txt` when it exists, `known_grammar.txt`, and then, from slice 7, `extra_known_words.txt`, `checker_stems.txt` and `avoid_words.txt` when they exist (Decided 2027-01-01). An edit to one of these files takes effect after the container restarts (Decided 2026-12-31).

**Locations (Proposed).**

| Item | Unraid | PC |
|---|---|---|
| Repository clone | `/mnt/user/appdata/jido-rebuild/` | for example `~/repos/jido-rebuild/` |
| Data folder | `/mnt/user/appdata/jido-data/`, mapped to `/data` in the container | `data/` inside the clone, listed in `.gitignore` |
| API keys | variables in the container settings (11.8) | `.env` in the clone, never committed |

**`JIDO_DATA_DIR`.** The program reads the data folder's path from the environment variable `JIDO_DATA_DIR`, with `./data` as the default in development. The chain on Unraid has three links: the container settings map the host folder to `/data`, the Dockerfile sets `ENV JIDO_DATA_DIR=/data`, and the program loads `jido.toml` and every other file from that path. The program never sees the host path. On the PC the variable stays unset unless a different folder is wanted.

---

## 12. Failure handling and logging

### 12.1 Step statuses (Decided)

Each card has a status per step: dictionary lookup, furigana, pitch, sentence, expression audio, sentence audio. The reference's "partial failure" label is retired, since it covered cases that needed no data and cases where the user stepped in. The new statuses:

| Mark | Meaning | Examples |
|---|---|---|
| ✓ | Done | |
| ✎ | Entered by the user | pitch entered manually |
| – | Skipped or not applicable | pitch skipped by the user, furigana for a kana-only word |
| ✗ | Failed | no dictionary match, a kanji word with no furigana data, a failed API call |

### 12.2 Summary layout (Decided)

The summary has two groups.

**Cards created.** A card exists. The group lists the cards that need a look:
- **Needed your input:** steps entered by hand.
- **Skipped by you:** steps skipped, for example pitch.
- **Data gap:** a kanji word whose furigana data is missing from the data sets or does not match the chosen reading. Over the full dictionary, of 250,206 written-form and reading pairs, 7,048 return no furigana data (2.8%) and 4,000 return a mismatched reading (1.6%). Pitch is not a data gap: a pitch with no row after all four steps in section 7 always reaches the manual prompt, so it ends as ✎ (entered by you) or – (skipped by you), and 13.1 does not count either as an issue. The lines are `✗ word: furigana (no data found)` and `✗ word: furigana (mismatched reading)`.
- **Sentence has unknown words:** a sentence with a valid structure, kept after the retries ran out or an API error ended the loop (6.6), listed with its unknown words.
- **Sentence highlight problem:** a sentence with the problem `no_span`, kept because no attempt had a valid structure (6.6), listed with its problem (`✗ word: no colored span`). The card works. When the sentence also has unknown words, they are listed on the same line (`✗ word: no colored span; unknown words: 景色`), and the card is not also listed in "Sentence has unknown words" (Decided 2027-01-01).
- **No sentence:** every attempt failed to return both sentences, through invalid JSON, a missing field, or an API error (an `anthropic.APIError` that remains after the SDK's retries, Decided 2026-12-23) (6.6). The card has empty Sentence, Sentence Meaning, and Sentence Audio fields and needs the add-on's sentence action (10, item 8). The lines are `✗ word: invalid JSON`, `✗ word: missing field` and `✗ word: API error: <text>`.
- **Audio failed:** an audio step that failed after its retries (8). The lines are `✗ word: expression audio` and `✗ word: sentence audio` (Decided 2026-12-23).

**Complete** counts the created cards that appear in none of these groups. A step names at most one group, and a card appears in every group that one of its steps names (Decided 2027-01-01). The furigana of a kana-only word puts it in no group, and it is recorded as not applicable in the detailed log only.

**Cards not created.** No card exists.
- **No match found:** one bare word per line, as typed (a する or な suffix stays), indented four spaces, with no marks, so the block can be copied into an input file (4.1).
- **Skipped:** words skipped at a prompt or as duplicates, with the reason in parentheses after the word: skipped at the entry prompt, skipped at the reading prompt, skipped at the sense prompt, or duplicate (existing card kept).

**Counts and lines (Decided 2026-12-23).** Only "Cards created" and "Cards not created" add up to "Words processed", because one card can appear in several groups. The count of a group is its number of cards, and a card gets one line per step, so a card with two failed audio steps counts once and has two lines. Identical lines in a group print once, at the place of the first, while the count includes every entry. In the text after the word (a step's text or a skip reason), each run of whitespace becomes one space, so an error text stays on one line. "Words processed", "Sentences", "Cards created", "Complete" and "Cards not created" always print. The other groups print only when they have entries.

**Repeats** are listed on their own line below the groups with the count of entries, for example `Repeats: ご来光 (2), その他に (3)`. The line prints only when a word repeats. Words are counted by the form the log shows, so a word with a stripped する or な suffix is not counted as a repeat when one entry creates a card and another is skipped (15, item 50) (Decided 2026-12-23). A word that never produced a card stays in the no-match list, even when a differently spelled word was created later. No retry action and no linking between differently spelled words are planned, because the local lookup resolves alternate forms on the first attempt.

Sample summary (an illustrative 20-word run):

```
=== Jido Import Log ===
Deck: 日本語：単語
Date: 2026-11-27 11:13 PM
Model: claude-sonnet-5-5 · Prompt: v4 · JMdict: 3.6.2 (2026-11-23) · Window: 14 days
Words processed: 20
Sentences: 17 generated, 14 on first attempt, 2 after retries, 1 kept with unknown words
Cards created: 17
    Complete: 13
    Needed your input: 1
        ✎ 富士山: pitch accent entered manually
    Skipped by you: 2
        – 山梨県: pitch accent
        – 登山客: pitch accent
    Sentence has unknown words: 1
        ✗ 訪れる: 景色
Cards not created: 3
    No match found: 2
        世界文化遺産
        吉田ルート
    Skipped: 1
        登山 (duplicate, existing card kept)
```

The header lines show the model, prompt version, JMdict version with its dictDate, and the window N. The Sentences line counts the sentence outcomes, and a repeated word counts once per entry in every group. In slice 6a the line reads `Sentences: G generated, G on first attempt`, and the parts that need the checker or a retry (`after retries`, `kept with unknown words`, `kept with a highlight problem`) are left out until slice 7. A kept `no_span` sentence counts in `kept with a highlight problem` and not in `kept with unknown words`, also when it has unknown words. The part comes last. `generated` and `on first attempt` always print, and every other part prints only when its count is above 0, for example `Sentences: 18 generated, 14 on first attempt, 2 after retries, 1 kept with unknown words, 1 kept with a highlight problem` (Decided 2027-01-01). Cards with no sentence appear in the "No sentence" group (Decided 2026-12-23). With the local lookup, 登る, ご来光, and その他に from the 2026-11-21 run would resolve, and ゴミ箱 would need no manual pitch.

### 12.3 Detailed log

The detailed log follows the summary after one blank line and starts with the heading line `=== Detailed Log ===`. It has one block per word with a line per step, using the marks above. The blocks follow the input order of the words (Decided 2026-12-23). A block starts with `N. word: meaning`. A word that was not resolved has no meaning, so its block starts with `N. word`, without a colon. A word with no dictionary match holds `✗ Dictionary lookup (no match found)` and the line `Remaining steps not run`. A skipped word holds `– Dictionary lookup (<reason>)`, with a reason of 12.2 such as `skipped at the sense prompt` or `duplicate, existing card kept`, and the line `Remaining steps not run` (Decided 2026-12-23). The furigana step shows `✓ Furigana`, `– Furigana (not applicable)`, `✗ Furigana (no data found)`, or `✗ Furigana (mismatched reading)`. The pitch step shows `✓ Pitch accent`, `✓ Pitch accent (from ごみ箱)` for a value taken from a sibling spelling, which the line names, `✎ Pitch accent (entered manually)`, or `– Pitch accent (no data found, skipped)`. A word with no sentence makes no sentence audio call, and the step shows `– Sentence audio (no sentence)` (Decided 2026-12-23). A failed audio step shows `✗ Expression audio (<error text>)` or `✗ Sentence audio (<error text>)`. Each run of whitespace in the text in parentheses becomes one space. The log records the JMdict version and dictDate.

**Sentence line (Decided).** A sentence that passes on the first attempt shows `✓ Sentence generation`. A sentence that needed retries shows the attempt count and one line per rejected attempt with its unknown words, then the accepted attempt, and any phrase rescue (6.6). When the retries run out, the line is `✗ Sentence generation (kept best of 4 attempts; unknown words: ...)`, followed by the rejections and the attempt that was kept. The rejected sentences stay in the database, and the log file lists only attempts and words. Structural problems show as `invalid JSON`, `missing field`, and `no colored span` (a span is missing in either language, 6.9). A kept sentence with a structural problem shows `✗ Sentence generation (kept attempt N with a highlight problem: ...)`. When no attempt returned both sentences, the line is `✗ Sentence generation (no sentence after 4 attempts: ...)` and the card has empty sentence fields. The counts in these lines are the number of attempts made, so the loop's lines keep their form and one attempt reads `after 1 attempt`.

**Slice 6a sentence lines (Decided 2026-12-23).** Slice 6a makes one attempt and has no vocabulary checker (14.3). Its lines are `✓ Sentence generation`, `✗ Sentence generation (no sentence after 1 attempt: invalid JSON)`, `✗ Sentence generation (no sentence after 1 attempt: missing field)`, `✗ Sentence generation (API error: <error text>)` for a call that returned no reply after the SDK's retries, and `✗ Sentence generation (kept attempt 1 with a highlight problem: no colored span)`. The line `kept best of N attempts` and the lines for rejected attempts need the checker and start in slice 7.

**API error after earlier attempts (Decided 2027-01-01).** When an API error ends the loop and an earlier attempt is kept (6.6 step 5), the main line describes the kept attempt, and N counts the attempts made, the failed call included: `✗ Sentence generation (kept best of N attempts; unknown words: ...)`. A kept `no_span` sentence has the main line for a highlight problem above, with the number of the kept attempt. Under the main line come the rejected attempts, then `attempt N failed: API error: <error text>`, and then the attempt that was kept. When no attempt is kept, the main line is `✗ Sentence generation (API error: <error text>)`, as in slice 6a, with the rejected attempts under it.

```
    ✗ Sentence generation (kept best of 3 attempts; unknown words: 景色)
        attempt 1 rejected: unknown words 景色, 眺める
        attempt 2 rejected: unknown words 景色
        attempt 3 failed: API error: Connection error.
        kept attempt 2
```

An example of two words in the detailed log:

```
3. 目指す: to aim at; to aim for
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✓ Sentence generation (2 attempts)
        attempt 1 rejected: unknown words 達成, 目標
        attempt 2 accepted
        phrase rescue: 背が高い
    ✓ Expression audio
    ✓ Sentence audio
4. 訪れる: to visit; to call on
    ✓ Dictionary lookup
    ✓ Furigana
    ✓ Pitch accent
    ✗ Sentence generation (kept best of 4 attempts; unknown words: 景色)
        attempt 1 rejected: unknown words 景色, 眺める
        attempt 2 rejected: unknown words 景色
        attempt 3 rejected: unknown words 景色, 絶景
        attempt 4 rejected: unknown words 景色
        kept attempt 2
    ✓ Expression audio
    ✓ Sentence audio
```

### 12.4 Other requirements carried from the reference backlog

Session-level duplicate tracking for concurrent writes, whitespace stripping on inputs, a confirm prompt before quitting on Ctrl+C, and separate handling for different exception types.

### 12.5 Crash recovery (Decided 2026-11-27)

A crash or interruption during a file import loses the run, and a rerun starts from the beginning. There is no checkpoint file and no decision log. A crash loses the interactive choices, and regenerating the cards takes about 2 to 3 minutes for 100 words (estimated from 6.14 and 8) and spends Anthropic and Azure usage again. A rerun writes audio files under the same hash names and overwrites the earlier files. Devonte has lost runs before, and the rerun cost is acceptable to him.

Considered and not adopted: a decision log that appends each answer to a decision request to a run file, with a `--resume` flag, and a full checkpoint that also appends each finished card. Decision requests are values the front end returns (4.4), so a decision log can be added later without changing an interface. The add-on route needs no recovery: the server is stateless, the add-on writes only after the summary dialog is confirmed, and a rerun regenerates from the Expression.

---

## 13. Front ends and packaging

- **CLI (decided 2026-11-29, slice 8).** An installable `jido` command through a `pyproject.toml` entry point, replacing `python -m jido.cli`. The details are in 13.1.
- **Subtitle and text import (planned, after the core slices).** Tentative defaults are in 13.2 and are revisited when the feature is designed.
- **Browser extension (possible).** Look up words while browsing and send them to the pipeline.
- **Web app (not planned).** Upload a file and answer the decision prompts in the browser, with mobile support. It would be reachable over the internet, so it needs authentication first. The decision-request interface (4.4) is not tied to any front end, so the door stays open at no cost.

The add-on dialogs are in section 10, and the subtitle import defaults are in 13.2 (15, item 29).

### 13.1 CLI (Decided 2026-11-29)

**Start.** One command, `jido`, with two optional options.
- `--deck`: the deck name inside the `.apkg`. The default is the `deck_name` setting (11.7), `日本語：単語`.
- `--output`: the output file name without `.apkg`. The default is a timestamp, for example `jido-2026-11-29-0223`, so an export never overwrites an earlier one.
- The program asks neither question at startup. **Proposed:** before the first prompt it checks that the data files exist, and it stops with a message naming the problem. **Decided 2027-01-01:** it also checks at its start that the deck has a known word. The check counts the deck's known words only, and the program stops with the same message as the refusal of `/generate` (6.7). The start line shows the time of the last known-word sync (11.2).

**Session.** One session holds every word until `export`, as in the reference. A word can be typed, and a file can be imported before and after typed words, so one `.apkg` can hold the words of an import and the corrected words typed afterward. The prompt accepts:

| Input | Action |
|---|---|
| a word | Resolve it and queue it for generation |
| `import <file>` | Import a file (`import` alone asks for the name) |
| `status` | Print the session summary so far |
| `export` | Write the `.apkg` and the log, and end the session |
| `exit` | Leave the session |

- **Import files.** A relative name is read from `input/` in the data folder (11.10), and an absolute path is used as given. The file is split on `input_delimiter` and asks to continue every `continue_every` words (4.1).
- **Unexported cards.** The cards live in memory until `export`. `exit` with unexported cards asks "N cards not exported. Export first? [Y/n]", and Ctrl+C asks for confirmation (12.4). Closing the terminal ends the session and loses the cards. The nightly Appdata Backup stops the container (11.9), which also ends a session left open overnight. Crash recovery stays out (12.5).
- **Not planned:** a dry run, and a resume flag.

**Summaries.** One builder produces the groups of 12.2 for three uses.
- **End of an import.** The program waits for generation to finish (about 7 s per word, up to about 26 s with retries) and prints the groups for that import. Failed and skipped words appear in their groups (12.2), and only the no-match list prints one bare word per line, so it can be copied (Decided 2026-12-23). Fully successful words are not listed.
- **`status`.** The same groups for the whole session, from the first word. It waits for pending generation, writes no file and changes nothing.
- **The log at `export`.** The same summary, followed by the per-word blocks of 12.3. **Proposed (slice 8):** the log file has the file name of the package with its extension replaced by `.log`, for example `jido-2026-11-29-0223.log`.

**Screen.** The output uses the `rich` library for color, rules and tables, and the `prompt_toolkit` library for line editing, word history and the bottom line. The core never calls `input()` (4.4), so the screen layer holds all of this. Output piped to a file, or with `NO_COLOR` set, is plain text, and the log file is always plain text.
- **Word header.** A word that needs no prompt prints one line, `✓ 4/100  食べる (たべる)  to eat; to live on`. A word that asks a question gets a rule with the word and the counter, `━━ 開く (7/100) ━━━━`. The counter appears only in an import. A word that fails at lookup prints `✗ No match found` at once. The generation workers print nothing.
- **Prompts.** Each prompt ends with its choices on one line: numbers and `s` to skip. A single entry, reading or sense is accepted without a question, and every word ends with a line that shows the entry, reading and sense chosen.
- **Marks.** ✓ done (green), ✎ entered by you and – skipped (yellow and dim), ✗ failed (red), and `!` for the duplicate warning. The marks carry the meaning, so the output stays readable without color.
- **Bottom line.** A line fixed at the bottom of the terminal, redrawn about twice a second from counters that the workers update, so nothing prints into the line being typed. It shows only while a prompt waits.

```
At the main prompt:   Commands: import <file> · status · export · exit      idle · 96 cards ready
During an import:     Importing chapter5.txt          resolved 4/100 · generated 2/3 · 1 issue
At the end of an      (a progress line replaces the bar)
import:               Finishing 14 cards… ━━━━━━╸━━━ 9/14
```

- **Issues.** The issue counter counts cards that failed or came out flawed: no match found, a sentence kept with unknown words, a sentence highlight problem, no sentence, audio failed, and a data gap (12.2). Outcomes that the user chose (a duplicate skip, a skipped pitch, a manually entered pitch) do not count. They appear in `status` and the log. The counter can rise after the user has moved on, because a sentence's unknown words are known only when its generation finishes.
- **Fallback.** Slice 8 checks the bottom line in the Unraid console. If it misbehaves, the screen keeps the same styling and shows progress only while the program waits.

### 13.2 Subtitle and text import (tentative defaults, 2026-11-30)

These defaults were set so the other sections stay compatible with the feature. Devonte will revisit every one of them when the feature is designed. The feature reuses the resolve and generate stages (4.4) and the same card pipeline.

- **Command.** `extract <file> --top N` in the CLI session. The file is read from `input/` in the data folder (11.10). The format follows the extension: `.srt`, `.ass`, and `.vtt` as subtitle files, and `.txt` as plain text. `N` is the percentage of words that become cards.
- **Word selection.** fugashi splits the text. Particles, auxiliaries, and punctuation are dropped. Known words (6.5) are dropped before the percentage applies. The remaining words are ranked by frequency in the file, and the top `N` percent are kept in dictionary form.
- **Choosing the entry, reading, and sense (Decided 2026-11-30: automatic).** One LLM call per word picks the entry, the reading, and the sense from the context of the line, or answers "unsure". The calls run in parallel. The pick arrives in the `suggested` field of each decision (4.4). In extract mode the CLI accepts it with no prompt, because Devonte does not know the meanings of the words in the media and cannot judge the pick. Only a word the LLM marks unsure raises the normal prompt, with the line shown above the options. A duplicate is skipped and listed. The end-of-import summary lists every pick (reading and sense), so one pass can catch a wrong one, and the source line in Notes shows the context on the card.
- **Pitch.** Kanjium, then the manual prompt (7).
- **The sentence on the card.** The generated sentence stays the card sentence (6.13).
- **The source line.** The line where the word occurs, with one line before and one after, goes in a `div` in the Notes field of the same Jido Model note type. When a word occurs in several lines, the longest line is used, and ties go to the earlier line. The line has its formatting codes removed and is HTML-escaped first (5.1). A later script can move the `div` into a field.
- **Deck.** A deck named for the media.

Open for the feature design: how accurate the LLM picks are and what counts as unsure (both settled by trial and error), how the LLM pick is checked, and whether the percentage applies before or after the lookup.

---

## 14. Testing and rebuild plan

### 14.1 Golden examples

Real words with the exact accepted card output, one per behavior:
- A usually-kana word typed in kana (おいしい): the card shows おいしい, pitch comes from the 美味しい row through the fallback, and furigana is not applicable.
- Kana input of a kanji word (にごす, for 濁す, whose entry has no `uk` sense): no match, and the word goes to the no-match list as typed.
- Sentence action checks (10, item 8): a blank Pitch Type written as 0 with the diagram cleared, a Reading with a stray 〜, and an empty Reading (うそをつく).
- Sentence action on a note whose Audio field is filled (Audio unchanged) and on a note whose Audio field is empty (Audio written).
- A word typed in an alternate form (登る), and its restricted senses (昇る).
- A typed form that belongs to several entries (上る): the のぼる entry is listed before the あがる entry, because 上る is its first-listed form.
- A kanji and kana mixed alternate form (ご来光).
- A word with several readings (開く).
- Restrictions by reading (4.2): 今日 with きょう omits the sense that applies only to こんにち, and 明日 with あした omits the sense that applies only to あす.
- A word with several senses.
- A word missing from Kanjium under the spelling of its Expression, resolved by the fallback (ゴミ箱).
- A kana-only word, where furigana is not applicable (ルート).
- A word typed with a する or な suffix, where the stem matches an entry with the right part-of-speech code and the card shows the stem (勉強する gives 勉強).
- A word typed with a suffix whose stem matches an entry without the right code. It goes to the no-match list as typed.
- A word with no dictionary entry (世界文化遺産).
- A word where furigana data is missing.
- A duplicate word, and a word that shares an expression but differs in reading or sense.
- A word repeated within one run (a second 登る in the same file) raises the duplicate prompt.

Tests use the small pinned extract of the JMdict file (4.5).

**Card-data goldens (slice 2).** Real words with the exact card data. The tests are the source of truth for the values (`tests/integration/test_card_data_golden.py` and `tests/integration/test_pitch_golden.py`).
- これ as a pronoun takes its pitch from the 此れ row, and これ as an interjection takes its own row.
- 遇う read あしらう takes its pitch through the kana sibling rule (step 4 in section 7).
- 麦酒 read ビール finds no row, so the pitch prompt appears. A skip gives type 0 and an empty Pitch Accent field.
- 可愛がる has no furigana row.
- 開く with both readings. 開く with sense 1 (五段動詞／他動詞／自動詞) and 勉強 with sense 4 (する動詞／他動詞／自動詞), each checking the Notes label line and the kanji block.
- 食べる and 数える: the Notes field and the kanji block.
- ゴミ箱: the Reading field, and the plain-kana reading ゴミばこ.
- The pitch decision: the range is 0 to the mora count, and a bad number is asked again.

The real-data goldens load the full data files, are marked `full_dictionary`, and run by hand with `pytest -m full_dictionary`. The goldens that need only the pinned extract run in CI. The pitch goldens read the real `accents.txt` and are skipped when it is missing, as in CI.

### 14.2 Known-word checker test set

Sentences with expected pass or fail verdicts covering numerals, counters, conjugated forms, readings that differ from the deck's, names, compounds, multi-word expressions, katakana words, and the exceptions file (6.5). Built up through trial and error, starting from the matching rules in 6.6.

### 14.3 Slices and done-when lists (Proposed order; done-when lists drafted 2026-11-28 for review)

Every slice also passes `ruff check`, `ruff format`, and `pytest` (Appendix A). A slice is finished when its done-when list passes, and the result of each item is reported.

1. **Lookup and resolution with the decision interface**, including the JMdict index and the kana index, sense filtering, the suffix fallback, and the duplicate prompt against a stub deck mirror. Done when:
   - The lookup golden examples in 14.1 pass against the pinned extract: the alternate form 登る, the restricted senses of 昇る, the multi-entry 上る with the のぼる entry listed first, ご来光, the readings of 開く, the reading restrictions of 今日 and 明日, the suffix cases, the no-match words (including kana input of a kanji word, にごす), the duplicate cases, and a word repeated within one run.
   - The core never calls `input()`. A scripted front end answers decision requests from a list, and one test drives a full resolution that way.
   - Decision requests and the resolved object are plain data that convert to the JSON shapes in 4.4.
   - The parity test (14.4) runs on the real deck, and its failure list is empty or each remaining entry is understood.
2. **Card data**: furigana, pitch through the four-step lookup, the pitch decision, Pitch Type and the SVG, notes, kanji info, and the card-data assembler (`CardData`, `build_card_data`). **Finished 2026-12-13.** Done when:
   - The golden examples for these steps pass: ゴミ箱 takes its pitch from ごみ箱 and the log says so, ルート and おいしい have furigana "not applicable", and a skipped pitch gives type 0 with an empty diagram.
   - The Reading conversion turns `食[た]べる` into `たべる`, and a katakana reading stays katakana.
   - The kanji block for 青春 reads `青: blue, green` and `春: springtime, spring (season)`, a word with no kanji gets no block, an override file entry replaces KANJIDIC2's meanings, and `kanji_meanings` sets the cap.
   - Pitch Type is derived from the downstep number and the mora count (types 1 to 4), and the SVG matches the reference's output or each difference is explained. The explained differences are the HTML escaping of the reading, a leading small kana counted as its own mora, and a mora with two small kana. The comparison with the deck, which compares the new output with the fields stored on the notes, shows what the stored fields hold: of the 1,818 notes with pitch data, Pitch Type matches for 1,707 and differs for 111, and the SVG matches for 1,713 and differs for 105. The differences come from stored data.
3. **The grammar file loader, prompt building, reading the first text block of the response, and sentence generation.** Done when:
   - The loader skips `#` lines, and `seed_known_grammar.py` produces the 179 points.
   - The prompt is built with the "Known words" and "Grammar list (closed)" sections and matches prompt v5 (accepted 2026-12-20, 6.13).
   - From saved replies (14.6), the code reads the first text block, parses the JSON, checks the span in both sentences, and sets the final color for each pitch type, including an rgb value written with different spacing.
   - A reply with invalid JSON, a missing field or no span fails the structural check with its reason code (6.6, 6.9). Slice 7 tests how these failures use the retries.
   - The hand-run live test returns a reply of the expected shape.
   - Devonte reviews 30 sentences from the app's own prompt, using the Quartet seed words of the v4 runs, with the tags of 6.11. The review findings are compared with the v4 findings (6.13). The review is one sitting and needs no code. Done by hand 2026-12-20 (6.13). The first-attempt pass-rate comparison with v4 needs the vocabulary checker and moves to slice 7.
4. **Audio**, including retry with backoff on every failed synthesis, a 429 included, and a test of concurrent speech synthesis. **Finished 2026-12-22.** Done when:
   - Expression audio and sentence audio are written under the `jido-` names of section 8, and a rerun overwrites the same file.
   - With a simulated canceled result with `TooManyRequests`, the call retries with backoff, and after the last retry `synthesize` returns no audio and the last error text. A completed result without audio counts as a failed attempt.
   - The hand-run live test sends 60 calls from 10 threads on one shared synthesizer, and every call succeeds. Run by hand 2026-12-22 with 5 threads and 2026-12-23 with 10 threads (8).
5. **Export through genanki.** **Finished 2026-12-22.** Done when (Decided 2026-12-22):
   - An export function takes a list of cards (the ten field strings in the order of 5.1 and the audio file paths), a deck name and an output path, and writes an `.apkg`. It does not create the output folder and writes no log. Assembling a card from `CardData`, the sentence reply and the audio names belongs to slice 6 (11.10). Before it writes anything, the function checks that every audio path exists as a file, and that every `[sound:name]` tag in the Audio and Sentence Audio fields names the base name of one of the audio paths. Otherwise it raises an error that names the card and the file or tag. A card whose audio failed (8) passes an empty field and no path, and the export treats it like any other card. A path shared by two cards, such as the expression audio of two senses of one word, goes into the package once. The function writes straight to the output path. A failure after the checks leaves a partial file at that path. The error names the path, and the default output name is a timestamp (13.1), so the next export writes a new file and the partial file stays until Devonte deletes it. Built: `write_package(cards, deck_name, output_path)` and `deck_id_for(deck_name)` in `jido.export.package`, with `ExportCard(fields, audio_paths)` and `ExportError`. Before it writes anything it checks, for each card in order, the field count, that each audio path is an existing file, and that each `[sound:name]` tag in Audio and Sentence Audio names one of that card's files. An error starts with the card position and its Expression, and the field-count error gives the position only. A shared audio path is listed once. The function creates no folder, writes no log, and catches no genanki error. `deck_id_for("日本語：単語")` is 432561740.
   - Before the import check, a read-only check in Anki's debug console (Ctrl+Shift+;) shows that the live "Jido Model" has the ID 1098463829, the ten field names in the order of 5.1 and the templates "Card 1" and "Card 2", and that no "Jido Model+" note type exists. Run by hand 2026-12-22: the live note type matches. In the same console, the live Jido Model's CSS and four templates equal the repository files (5.3).
   - A sample `.apkg` made from a saved card (登る, the lookup golden of 14.1, entry 1352570, sense 1, with the sentence 毎朝、近くの山に登ります。 and the saved clips of `tests/fixtures/audio/`, which were made from 登る and that sentence) imports into Anki on Devonte's machine. The sample script takes the field values for 登る from the slice 2 card data, writes the English sentence by hand, and copies the clips under their `jido-` names (8) so the sound tags match the files. The fields are in the order of 5.1, and both cards show the content and order of `assets/sample_card.png`, with Notes as 5.1 defines it (the `jido-pos` line and the kanji block, with no furigana brackets). The sample predates that Notes layout. Built: `scripts/make_sample_apkg.py` builds the sample with the reading のぼる, the Sentence Meaning "Every morning I climb the mountain near my house.", pitch type 1 and the color `rgb(141, 211, 111)`. Its options are `--output` (default `data/exports/jido-sample.apkg`) and `--deck-name` (default `DEFAULT_DECK_NAME`). It reads the real data files, takes about 10.6 s and peaks at about 1.25 GB. Run by hand 2026-12-22: a spare Anki profile imported the sample package, and both cards matched `assets/sample_card.png` with the ten fields in order.
   - The package's model ID is 1098463829, and a second import of the same package creates no note type with a suffixed name and no second deck. Built: `build_model()` in `jido.export.model` returns the model with the ID 1098463829, the name "Jido Model", the ten fields in the order of 5.1 and the templates "Card 1" and "Card 2". Run by hand 2026-12-22: the second import of the same file was skipped as already present, because genanki's default GUID comes from the fields and the same fields give the same note, and it created no "Jido Model+" and no second deck.
   - The four template files are the reference's files, byte for byte, and the CSS is the reference's file cleaned of rules that no template uses (5.2). Run by hand 2026-12-22: a package with the cleaned CSS, imported over the existing Jido Model, replaced its CSS and created no second note type (15, item 42).
   - `genanki` is pinned at 0.13.1, and genanki's leftover temporary file on each export is a known limitation. In genanki 0.13.1, `write_to_file` creates the output file and writes the collection and the media list into it before it reads the first media file, so a missing media file raises an error after the output file exists, and the closed package at that path lacks that file and every media file after it. `genanki==0.13.1` is pinned in `pyproject.toml`.
   - Accepted gaps (Decided 2026-12-22), next to the partial-file limit above: (1) the export function does not check audio file names across cards. Two paths from different folders with the same file name would collide in the package, and the program writes all audio to one folder under hash names (8), so one name is one file. (2) genanki 0.13.1 leaves its temporary collection file after every export, successful or not, one small file per export in the container's `/tmp` (5.3). (3) `_silence.mp3` stays in the Anki media folder and is not shipped (5.2).
   - `deck_name` is a `Settings` field with the default `日本語：単語`. Built with the constant `DEFAULT_DECK_NAME` and checked as 11.7 describes. The suite stood at 3587 passed at the start of the slice and 3632 passed, 158 deselected at the end.
6. **Database, API, and generation log**, built in two branches (Decided 2026-12-23). Slice 6a is the database and migrations, the deck mirror, the generation log, card assembly, the run log and the per-word pipeline with its worker pool. Slice 6b is the HTTP routes of 11.5, the container on Unraid and the Appdata Backup check, and it comes before slice 9. The CLI of slice 8 calls the slice 6a code in the same process and needs no route.

   **Slice 6a.** **Finished 2026-12-23.** The suite stood at 3777 passed, 158 deselected at the end. The live burst test (60 audio calls from 10 threads on one shared synthesizer) was run by hand 2026-12-23: every call returned audio, in 7.91 s (8). Done when:
   - Migrations apply to an empty database in order, the version is stored in `PRAGMA user_version`, and the backup before a migration is made with `sqlite3.Connection.backup`.
   - The `known_words` and `generation_attempts` tables match 11.2, a snapshot write replaces the previous copy in one transaction, and an empty snapshot is rejected.
   - Ten workers inserting attempt rows at the same time finish with no "database is locked" error.
   - The deck mirror implements `DeckLookup` (`matching(expression, reading)`) over `known_words`. The db layer takes finished rows: the Expression and the Meaning as field text (5.1) and the Reading in kana. The conversion of a snapshot belongs to the sync endpoint of slice 6b. Built: `DeckMirror` in `jido.resolution.deck_mirror`, the field-text function in the core module `jido.field_text`, and a duplicate check that compares deck notes as given and no longer calls `html.unescape`.
   - `assemble_card` in `jido.cards.assembly` takes CardData, the model's two sentence strings and the two audio paths, and returns an `ExportCard`. The Resolved object is needed earlier, for the audio text and the audio file names. The `ExportCard` holds the ten fields in the order of 5.1, Pitch Type as a string, `[sound:name]` tags in Audio and Sentence Audio, the sentences recolored for the Pitch Type (6.9), and the audio paths.
   - `generate_card(resolved, card_data, deps)` returns a `CardResult` that holds the `ExportCard`, the step outcomes and the attempt rows, and the worker pool runs `worker_count` workers and collects the results. The sentence step makes one attempt with the structural check of the reply (`parse_reply` and its problem codes) and no vocabulary checker and sits behind one function, `generate_sentence`, that the slice 7 retry loop replaces. `Deps` holds the finished system prompt: the caller passes the known-word list to `build_system_prompt` (Decided 2026-12-23). Slice 7 passes the `Deps` with each `submit` call and builds the first system block from the current known words and the second from the current recent words and the words of the imported file (6.8; the slice 8 CLI passes them, and `/generate` sends none, 6.5), so every word uses the current lists, in the prompt and for the checker. In slice 6b the list is empty. A sync therefore reaches generation without a restart, and a finished card changes only the second block, so the cached first block stays the same between syncs (Decided 2026-12-31). The pipeline runs without the checker as a path used by tests and live checks, and the empty-set guard of 6.7 arrives in slice 7 with the vocabulary builder that loads the known words. An `anthropic.APIError` or a failed audio call marks that step ✗ and the card is still made, with empty sentence fields as in 6.6. Any other exception propagates through `future.result()`, and an `OSError` from `write_audio` propagates. A word with no sentence skips the sentence audio call. The front end (the slice 8 CLI or the slice 6b server) chooses the paths and calls `write_package`, and the tests drive the pool and the writers directly.
   - Built: `jido.pipeline`. `CardPool` is a context manager. `submit` queues one word and returns a `Future`. `results()` returns the cards in submission order and can be called repeatedly. It must be called inside the `with` block, because leaving the block cancels the words that have not started. It raises at the first failed word in submission order, without waiting for later words. Each worker runs `generate_and_record`, which opens its own database connection after the audio steps and inserts the attempt rows. The rows hold the model's text as written. The log shows the resolved word (`user_input`) for created cards, and the typed text for no-match and skipped words.
   - A run writes the summary and the detailed log in the layouts of 12.2 and 12.3. `jido.runlog` builds the text and writes it with `write_log(path, text)`, the detailed log follows the input order, and the run log has its own language-neutral step record, into which the pipeline converts each step, so `jido.runlog` imports nothing from `jido.cards` or `jido.sentences`. `PROMPT_VERSION` and one formatter of the JMdict version with its dictDate feed the header and the attempt rows.
   - A failed audio synthesis leaves the Audio field empty on a new card and logs the step as failed (8), and both are checked here.
   - A fake client that raises `anthropic.APIError` gives the line `✗ Sentence generation (API error: <error text>)`, empty sentence fields, and a kept row with the problem `api_error` and `attempt_number` 1, and the card is still made (6.6, 11.2, 12.3).
   - `worker_count`, `model`, `max_tokens`, `timezone` and `window_days` are `Settings` fields, checked as 11.7 describes.

   **Slice 6b.** **Finished 2027-01-01.** The suite stood at 3809 passed, 158 deselected at the end. These checks were run by hand. On the PC, `/resolve` for 開く returned an entry decision with the entries 1202440 and 1586270, `/resolve` for 登る returned entry 1352570 with のぼる and sense 1, and `/generate` returned five ✓ steps, two mp3 files and one attempt row. On Unraid, the image was built, the container started, and `/resolve` and one `/generate` answered. Three simultaneous `/generate` requests all returned 200 with five ✓ steps, the time zone database loads, and the log has no "locked" lines. The archive of a manual Appdata Backup held `jido.db`, `jido.toml`, `known_grammar.txt`, the `dictionaries/` files and the audio files, and the container ran again after the backup. The scheduled 5 a.m. backup has not been observed yet. Done when:
   - The three routes known-word sync (`/known-words`, path Proposed), `/resolve` and `/generate` answer, and resolve and generate return the shapes of 4.4 (11.5).
   - The sync endpoint converts each row once, the Expression and the Meaning with `field_text` and the Reading with `reading_to_kana`, and passes finished rows to the db layer (10, item 3).
   - `/generate` rebuilds the card data from the `Resolved` values with `build_card_data`. It answers 422 for an unknown entry, for a sense number or a reading that does not belong to the entry, and for a `manual_downstep` that is outside 0 to the mora count or that is given although the pitch data has a row for the word. It does not check `user_input` or `meaning` (4.4, Decided 2026-12-31).
   - The generate route converts the step records and the audio files at the card's audio paths to the response of 4.4. `StepRecord` has no `to_dict`, so the route builds each step object.
   - `jido.startup` loads the data files and builds `Deps` and the pool. The server starts in this order: the data folder and the settings, the three environment variables (`ANTHROPIC_API_KEY`, `AZURE_SPEECH_KEY`, `AZURE_SPEECH_ENDPOINT`; a missing one stops the start and names itself), the `audio/` folder, the migrations with their backup (11.9), the data files (`jmdict.json`, `furigana.json`, `accents.txt` and `kanjidic2.json` in `dictionaries/`, then `kanji_overrides.txt` only when the file exists), the grammar list (`known_grammar.txt`), from slice 7 the three word files `extra_known_words.txt`, `checker_stems.txt` and `avoid_words.txt` when they exist (6.5, Decided 2027-01-01), the prompt, the client, the synthesizer, and then `Deps` and the pool. The port opens after that (Decided 2026-12-31). From slice 7, startup loads only the instruction text and the grammar list for the prompt, and the prompt blocks are built for each request (11.5, Decided 2027-01-01). A `known_grammar.txt` with no grammar point raises `StartupError`, which stops the start and names the file.
   - The server reads only `jmdict.json`, `kanjidic2.json`, `furigana.json` and `accents.txt` in `dictionaries/` (11.7). The scripts and tests that read the old names or the old folder change to the new names and folder in the same branch, and Devonte moves and renames the files on his PC once, after that task (Decided 2026-12-31).
   - Tests (Decided 2026-12-31):
     - The sync converts each field once (`&lt;b&gt;` is stored as `<b>`), and an empty snapshot and a bad row give 422 and keep the old rows.
     - Resolve returns every decision kind and all four statuses, converts the raw word, and ignores the note being regenerated. Choices that do not fit give 422.
     - Generate returns the fields, the audio and the steps, and writes the attempt row. A wrong entry, sense or reading gives 422.
     - Twelve requests at once with a `worker_count` of 10 run at most ten at a time, reach ten, and store twelve rows.
     - Tests for an API error that returns 200 and for the startup are not built.
   - By hand on the PC: the server starts, 開く resolves, and 登る generates.
   - The container (11.8) starts on Unraid with the data folder mapped to `/data` and `JIDO_DATA_DIR` set in the Dockerfile (11.10), and a request from the PC returns a response. The check confirms that the image holds the time zone data that the `timezone` setting needs, because `tzdata` is not a dependency of the package.
   - The archive of the Jido container from an Appdata Backup contains `jido.db` and `jido.toml` (11.9). This was checked with a manual backup on 2027-01-01: the archive held both files, and the container ran again after the backup. The scheduled 5 a.m. backup can be confirmed in the plugin log whenever convenient and does not hold the slice open (Decided 2027-01-01).
7. **Known-word sync and the validation loop.** Done when:
   - The checker test set (14.2) passes, with a test for each rule in 6.6 (blanking with ゲーム, phrase matching, auxiliary join, target forms, variants, counters, and `checker_stems.txt`).
   - A katakana word passes as known, a word in `avoid_words.txt` is rejected, and the target word is exempt (6.5).
   - The four sources of allowed vocabulary (6.5) are combined, a `window_days` of 0 gives strict mode, and the recent-words window reads the kept attempts in the log and counts each expression and reading pair once, even when a card was regenerated and has several kept rows.
   - The retry loop names the unknown words or the structural problem, stops after `sentence_retries` retries, and keeps an attempt in the order of 6.6 (valid structure with the fewest unknown words, then a reply with both sentences and a missing span, then an empty card), with ties going to the earlier attempt. Each of the three outcomes has a test, and each attempt row stores its `problem`.
   - A retry continues the conversation with all earlier turns of the word: the original user message, and then for each earlier attempt its reply text as an assistant turn and a user message that names its unknown words or its problem. An earlier attempt with no text block, or with text that is empty or only whitespace, adds no turn, and when no earlier attempt adds one, the retry sends the original user message alone (6.6, Decided 2027-01-02).
   - The prompt builder returns the first block (instructions, grammar, known words) and the optional second block, and `PROMPT_VERSION` is "v6" (6.8, 6.13, Decided 2027-01-01).
   - The checker gives the same result when it runs from 10 threads at once, and the vocabulary builder gives the same result when it is called concurrently (6.6, Decided 2027-01-02).
   - Each `/generate` request builds the prompt blocks and the checker lists from the current database rows and the files loaded at startup, off the event loop, and passes its `Deps` with `submit`. The build time is measured with 100 simultaneous requests (11.5, Decided 2027-01-01).
   - One test uses a reply with no span (kept and flagged `no_span`), and one uses attempts that are all invalid JSON (the card gets empty sentence fields) (6.6).
   - An API error on the third attempt after two valid replies keeps the better of those two and writes an `api_error` row with `attempt_number` 3 and `kept` 0. An API error on the first attempt gives the card with empty sentence fields and a kept `api_error` row (6.6, 11.2).
   - With no known word in the deck, `/generate` answers 422 with a string `detail` that names the sync, before any paid call, also when `extra_known_words.txt` holds words. The guard applies to every route that runs the checker, so the sentence action and the sentence check make the same check from slice 9. The server still starts with an empty table (6.7, Decided 2027-01-02).
   - `scripts/import_known_words.py` (name **Proposed**) fills the `known_words` table from the Anki export, one row per note with `is_known` 1, through the conversion function of the `/known-words` route and in one transaction. It refuses an empty file, stores a note with an empty Reading, and runs in the container with `docker exec` (6.7, Decided 2027-01-01).
   - The first-attempt pass rate of the app's own prompt is compared with the v4 results (6.13), moved from slice 3 (15, item 38). The words are Quartet 12 seed 2 (30 words, saved, v4 result 30 of 30) and a new draw of 30 Quartet 11 words, saved with its seed. The Quartet 11 result is reported as not directly comparable with the v4 result for Quartet 11, because the earlier word list was not saved. The v4 result of 30 of 30 was measured with the prototype checker, which passed 1,561 of 2,080 deck sentences against 1,543 for the match rule of this design (6.5), so a drop in the new run can come from the checker and not from the prompt. The v4 sentences are not rescored (Decided 2027-01-02). The check is the script `scripts/pass_rate_check.py` (name **Proposed**). Devonte runs it in his own terminal, because it makes paid calls, and Claude Code never runs it (Decided 2027-01-01).
   - The sync endpoint converts each Expression, Meaning and Reading (slice 6b) and replaces the snapshot, and the CLI reads the known set from the database.
   - The checker compares readings in hiragana, and the vocabulary builder converts the stored readings when it builds the lists, so the plain-kana reading ゴミばこ matches ごみばこ (6.5, Decided 2027-01-01).
8. **Installable CLI.** Done when:
   - `jido` runs from the container's console with `--deck` and `--output`. The deck name defaults to `deck_name`, and the output name defaults to a timestamp (13.1).
   - The session loop accepts a word, `import <file>`, `status`, `export` and `exit`. An import reads a file from `input/`, split on `input_delimiter`, strips whitespace, and asks to continue every `continue_every` words. Words typed before and after an import go into the same `.apkg`.
   - At the end of an import the program waits for generation to finish and prints the groups of 12.2 for that import. `status` prints them for the session so far and writes no file.
   - `exit` with unexported cards asks whether to export first. Ctrl+C asks for confirmation, and a word repeated within one run raises the duplicate prompt (4.6, 12.4).
   - The screen follows 13.1. The bottom line updates while a prompt waits and is checked in the Unraid console, and output piped to a file contains no color codes.
   - A file of about 10 words runs end to end, and its `.apkg` imports into Anki.
   - One chapter of about 100 words finishes in about 10 minutes (section 1), and the log shows the groups of 12.2.
   - The CLI does not run migrations. If it ever does, the runner first re-reads `user_version` after `BEGIN IMMEDIATE` (15, item 43).
   - The CLI checks that `ANTHROPIC_API_KEY` is set before a batch (15, item 47), and it creates the `audio/` folder before the pool starts (11.10).
   - The CLI checks at its start that the deck has a known word, and it stops with the same message as the refusal of `/generate` (13.1, 6.7, Decided 2027-01-01).
   - **Proposed:** the CLI reuses `jido.startup` to load the data files and build `Deps`.
9. **Anki add-on, a thin client of the server (10), built in the order given in section 10:** known-word sync, recolor, audio regeneration, sentence action, info function, sentence check, and the browser button. The summary dialog is built with the recolor action. The old-note conversion uses the one-time cleanup (10, item 2), the browser button, and "Sync known words now" (10, item 3), in that order. Done when, for each action:
   1. Known-word sync: the config loads, the menu entry runs, the server-off message appears when the server is stopped, the uploaded snapshot holds as many notes as the deck, and the check in 15, item 28 is recorded.
   2. Recolor: only the span colors change, a note with a blank Pitch Type is refused and keeps its colors (10, item 7, Decided 2026-12-31), the summary dialog lists the groups of section 10, a note edited while the dialog is open is skipped as "changed during the run" (compared by field contents), the progress window of the `CollectionOp` blocks interaction with the other Anki windows while the changes are applied (an own application-modal dialog replaces it if it does not), and the Undo result is recorded (15, item 27).
   3. Audio from the Reading: the Audio field is replaced, the file sits in Anki's media folder under the name that `write_data` returns (a repaired card gets a new name and the old file stays unused), Anki and AnkiMobile play the new audio after a sync, and a failed call leaves the old audio in place.
   4. Sentence action: each refusal reason of item 8 refuses a test note, a blank Pitch Type is written as 0 and the diagram is cleared when the final type is 0, both only when the sentence step succeeds, and Audio is written only when it is empty. A failed sentence or sentence audio call leaves the three sentence fields, Pitch Type and Pitch Accent as they were (Decided 2026-12-31), a failed expression audio call leaves only the Audio field as it was, and both list the note as Failed. With no known word in the deck, the route refuses with the 422 of 6.7 (Decided 2027-01-02).
   5. Info function: the kanji block is added to a deck or a selection, a second run changes nothing, and an override entry takes effect after the container restarts and the function is rerun.
   6. Browser button: several selected notes resolve and generate, Anki stays responsive during the network calls, and one converted old note shows its review history in Card Info (15, item 28). A note whose sentence step fails gets the other fields of the response, Pitch Type and Pitch Accent included, keeps its three old sentence fields, and is listed as Failed. Recolor, run on all the notes listed as Failed, sets the old sentence's colors to the current Pitch Type and leaves a note whose colors already match unchanged (10, item 1, Decided 2026-12-31). The backup restore test (10, item 4) is done before the conversion.
   7. Sentence check: a note whose sentence has an unknown word gets the tag, a passing note gets none, a second run removes the tag from a note that now passes, the target word, `avoid_words.txt`, and the recent-words window follow the generation rules (a recently generated batch passes while it is inside the window), the report lists the unknown words by the number of sentences affected, and a note with an empty Sentence is skipped and listed. With no known word in the deck, the route refuses with the 422 of 6.7 (Decided 2027-01-02).

   Notes for this slice (Decided 2026-12-31):
   - The add-on keeps at most `max_open_generate_calls` generate calls open (add-on config, section 10), because its request timeout includes the time a request waits in the server's queue (11.5). The limit counts only the calls that generate a sentence or audio: `/generate`, the sentence action and the call for audio from the reading. The question dialogs (`/resolve`), the sync, recolor, the kanji block and the sentence check are not counted, so the dialogs stay quick while words generate. A value that differs from the server's `worker_count` only changes how long requests wait or how many words run at once; nothing breaks unless the value is so high that requests time out in the queue. At 82 words per minute (6.14), about 164 words sent at once exceed the 120 s timeout, and the late ones are listed as Failed.
   - The route for audio from the reading needs a new function that sends SSML with `<sub alias>`, because `synthesize` sends plain text only (8).
   - The sentence action also serves words with no dictionary entry, so it needs a sentence function that takes no entry ID. `generate_sentence` takes a `Resolved`, which has one.
   - The shared secret is added with the add-on (11.5).
10. **Subtitle import, then the web app.** The done-when lists are written when each is designed (15, item 29).

**Why this order.** Lookup comes first, because every later step starts from a resolved word. Card data follows, since it needs the chosen entry and reading. Sentence generation needs the resolved sense and the Pitch Type for the color, so it follows card data. Audio comes before export, and export needs the card fields and the audio. The database and API come after the pieces they serve, and the validation loop needs the known words the database holds, so until then generation runs only in tests and live checks. The routes, the container and the backup check form slice 6b, which comes before the add-on. The CLI joins the pieces. The add-on calls the server's endpoints, so it comes last.

**Working rules.**
- One feature is in progress at a time.
- Each slice is cut into prompt-sized tasks in the chat with Devonte just before it starts. A task is one prompt to Claude Code, one reviewed result, and one commit. A branch holds the commits of one concept and reaches `main` through a pull request that passes CI.
- Before each pull request is opened, Devonte runs `/clear` and then `/code-review` in a fresh Claude Code session, and the findings become ordinary tasks (14.7).
- Claude Code takes its task from the prompt and reads this document as reference.
- Claude Code writes the tests for its own code, and they are thorough (Appendix A). Devonte reads them and learns from them.
- Every diff is reviewed, and each slice is compared with the reference implementation.
- A slice is finished when its done-when list passes, checked in the chat. After a change to a shared part, the full suite runs.
- New ideas go to section 15 and wait for Devonte's decision.
- The order changes only with Devonte's approval.

### 14.4 Parity test (Proposed)

A one-time script that checks the new lookup against words already in the deck.

1. Take every expression in the main vocab deck (2,316 notes at the last count). The test reads an Anki export placed in `data/` (**Decided 2026-12-02**): notes as plain text from the Browse window, with HTML and media references, the note type, and the deck included. The Audio field identifies the Jido-made notes in step 4, and the note type column separates the two note types.
2. Run each through the local matcher.
3. Check that the matcher finds an entry, and that the card's reading is one of the entry's readings.
4. For notes made by Jido, also check that the card's meaning matches one sense's glosses. Jido-made notes are identified by an Audio field that starts with `[sound:jido-`. Notes whose audio was redone are checked for expression and reading only. Roughly half of the deck came from other sources, and those notes get the expression and reading check only.

The report lists: counts for each check, words with no entry, words whose reading differs from every entry reading, meaning differences for Jido-made notes, and samples of Expression fields that contain markup or furigana (input for the one-time cleanup in 10, item 2). Meaning differences are flagged for manual review, since JMdict wording can differ slightly from Jisho's. Notes not yet converted to the new note type are expected to appear as failures and are listed separately. The test is the finish line for the lookup slice: the failure list is empty, or each remaining entry is understood.

### 14.5 Pre-build model test (Done 2026-11-26)

A throwaway standalone script (`haiku_test.py`, outside the Jido repository), run on Devonte's machine with his Anthropic key (the workspace has no Anthropic access).

**Method.**
1. Read the Anki export and the extra-known files and build the known set.
2. Draw 30 target words with a seed from a Quartet chapter, from words not in the known set.
3. Build the prompt from the system prompt, the cumulative grammar list (Genki 1 to 23 and Quartet 1 to the chapter), and the known list. The user message carries `Expression`, `Meaning`, and `Pitch Formatting Number: 0`.
4. Run the checker (6.6) on each sentence. On failure, retry up to 3 times and name the unknown words.
5. Write one TSV row per attempt (word, attempt, unknown words, phrase rescues, span flag, Japanese, English) and print the pass rate per round.

**Results.**

| Model and prompt | Runs | Result |
|---|---|---|
| Haiku 4.5, reference prompt plus vocabulary rule | Quartet 9 (seeds 1 and 2), 11, 12 (30 words each) | 67 to 71% first attempt, 92 to 93% after 1 retry. One word (循環) needed 3 retries. |
| Sonnet 5.5, same prompt | same four runs | 118 to 119 of 120 first attempt. At most 2 retries. |
| Sonnet 5.5, same prompt | Quartet 12, seed 2 | 29 of 30 first attempt |
| Sonnet 5.5, prompt v3, JMdict senses | Quartet 12 seed 2, Quartet 11 seed 1, Quartet 9 seed 1 | 30, 27, and 30 of 30 first attempt (6.13) |
| Sonnet 5.5, prompt v4, first JMdict sense, `known_grammar.txt` | Quartet 12 seed 2 once, Quartet 11 seed 1 three times | 30 of 30, and 28, 28, and 29 of 30 first attempt (6.13) |

**Haiku quality problems.** Wrong sense (だって), missing particle (向けて), repeated sentence (とも), wrong meaning (天敵, 施す), wide highlight (目指す), translation error (心が折れる), invalid JSON (本年, 攻撃), absent target (のがれる became 逃げる), wrong highlight (そもそも).

**Decisions from the test.** Model Sonnet 5.5 and prompt v3 (6.13), 3 retries (6.6), the checker rules (6.6), and the extra-known files (6.5). The test checks vocabulary only. Grammar compliance and teaching value rely on review.

### 14.6 Test doubles and saved API replies (Decided 2026-11-28)

Tests do not call Anthropic or Azure. A real call costs money, takes seconds, and returns a different sentence each time, so a test could not check for a fixed result. Tests replay saved replies.

- **Anthropic.** A short script calls the API and saves the replies as text files in `tests/fixtures`. Three replies are saved: a sentence that passes (`reply_ok.json`), a reply with no `<span` (`reply_no_span.json`), and a reply that is not valid JSON (`reply_invalid_json.json`). A sentence with unknown words (for the retry loop) is added in slice 7, when the retry loop is built.
- **Azure.** Two saved clips, `tests/fixtures/audio/expression_clip.mp3` (the text 登る) and `tests/fixtures/audio/sentence_clip.mp3` (the text 毎朝、近くの山に登ります。), saved by `scripts/save_audio_clips.py` and both committed, and a simulated canceled result with `TooManyRequests` for the retry with backoff (8). The Azure fakes keep their audio bytes in memory. The test does not play the audio. In slice 4 a fake synthesizer returns the saved clip's bytes in place of a real recording, and the tests check the code's behavior: the file appears under the right `jido-` name, a rerun overwrites it, and a simulated canceled result with `TooManyRequests` drives the retry with backoff. The checks that the Audio field holds `[sound:jido-....mp3]` and that a failure leaves the field empty and logs the step as failed belong to slice 6.
- **Dictionary.** The pinned JMdict extract (4.5).
- **Fake clients.** The code receives the Anthropic and Azure clients as parameters, so a test passes a fake client that returns the saved file.
- **Live tests.** One hand-run test per service makes a real call and checks the shape of the reply. It runs when the prompt, the model, or the voice changes, and a `live` marker keeps it out of normal runs.

**Saved replies and the live test (built 2026-12-19, recorded 2026-12-20).**
- `scripts/save_api_replies.py` makes one real call for the word 登る (meaning "to ascend; to go up; to climb") with `claude-sonnet-5-5` and `max_tokens` 2500, and writes `tests/fixtures/sentences/reply_ok.json`, `reply_no_span.json` (spans removed), and `reply_invalid_json.json` (text cut in half). It reads `ANTHROPIC_API_KEY` from the environment, exits 3 without it, exits 4 when `known_grammar.txt` is missing, and exits 5 when the real reply does not have `stop_reason` `end_turn` and parse. Devonte runs it himself in his own terminal. The script has its own `max_tokens` constant, which matches the settings default of 11.7, so the live test uses the same value, and its test checks 2500 (Decided 2026-12-31). The saved replies were made with 4000 and stay as they are, because the longest holds 623 output tokens.
- `tests/unit/sentences/test_saved_replies.py` replays those files through the fake client, the call wrapper, and the reply reader. `tests/live/test_sentence_call_live.py` (marker `live`, skipped without a key or grammar file) makes one real call and checks `end_turn`, a readable first text block, and a `<span` in both fields. Claude Code never runs the script or the live test, because it has no API key.
- The rebuild has no `.env` loader yet. `make_client` takes the key as a parameter, and scripts read `ANTHROPIC_API_KEY` from the environment (15, item 40).

### 14.7 Claude Code setup (Decided 2026-11-29; file contents Proposed)

The settings and hook files are created in slice 1 with the repository setup, and `.claude/settings.json` sits in the repository (11.10). The exact rule syntax and the hook flag name are checked against the Claude Code documentation when the files are written.

- **Stop hook (Decided).** A hook runs when Claude Code finishes a turn and executes `ruff check`, `ruff format --check`, and `pytest` in full every time. When one fails, the hook exits with code 2, which sends the output back to Claude Code so it keeps working. The script reads the flag that Claude Code passes to say the hook already fired during this turn, and stops after one repeat when a failure persists, so an unfixable failure cannot loop forever.
- **Deny rules (Decided).** Reads of `.env` and `.env.*` are blocked, with `.env.example` left readable, and so are reads of credential folders such as `~/.ssh`. The `data/` folder stays readable, because it holds files that Claude Code can use while working. Deny rules apply in every permission mode.
- **Allow rules (Decided).** Narrow rules let `ruff`, `pytest`, and read-only git commands (`git status`, `git diff`, `git log`) run without a prompt. Everything else prompts.
- **Permission mode (Decided).** Manual (`default`). Devonte reads each file edit before it applies. New interactive sessions start in `auto` on Claude Code v2.1.283 or later, so `permissions.defaultMode` is set to `"default"`, in `~/.claude/settings.json` or in the repository's `.claude/settings.json`. `Shift+Tab` changes the mode inside a session.
- **Code review (Decided).** `/code-review` is required before every pull request. Devonte runs `/clear` first, so the review reads the branch with no memory of writing it. It runs before the first push, because with no target the review covers the commits ahead of the branch's upstream plus uncommitted changes. After a push, the range is named: `/code-review main...<branch>`. **Proposed:** the `--fix` flag is not used, and each finding becomes an ordinary task with its own reviewed commit. `/code-review ultra` (a cloud review that needs a claude.ai login and usage credits after the free runs) is available when a branch warrants it.
- **CLAUDE.md (Decided).** One file, the text in Appendix A (about 90 lines). The Claude Code documentation recommends under 200 lines per file. When the file nears 150 lines, the Testing section can move to a path-scoped rule in `.claude/rules/` that loads only for `tests/**`. The line about functions that take `now` applies to source code and stays in `CLAUDE.md`.
- **Skills (Proposed).** None are needed yet.

---

## 15. Open questions

Status as of Draft 32: 27 items are resolved. 3 are checked during the build (27, 28, 34). 13 wait for later or are optional (1, 2, 6, 9, 10, 11, 17, 18, 32, 37, 38, 40, 41). 9 are accepted gaps (43, 44, 46 to 52). Item numbers stay fixed because other sections refer to them.

1. **[Later]** Maximum retries: 3 as a setting, supported by the tests in 14.5. Revisit with real runs.
2. **[Later]** Kanji info: whether it moves to a separate field later. The styling is settled as the inline markup of section 9.
3. **[Resolved]** Resolved in Draft 7: there is no catalog or import format, and grammar is one file (6.2).
4. **[Resolved]** Resolved in Draft 11: review history survives Devonte's reset method (6.5). The known rule also requires Card 2 not to be suspended.
5. **[Resolved]** Resolved in Draft 8: saved choices are dropped (11.1).
6. **[Later]** Style examples and the other prompt items (6.10), revisited after slice 3. The vocabulary rule is done (6.13).
7. **[Resolved]** Resolved in Draft 9: the cleaning rules for the old Front fields are decided (10, item 2). The parity test (14.4) confirms the field mapping. Changed in Draft 11: the cleaning runs once through Find and Replace and has no add-on code (10, item 2).
8. **[Resolved]** Resolved in Draft 21: an "add a new sense to the existing card" action is not planned, because a second sense of a word is a second card (4.6).
9. **[Later]** A shared secret on the endpoints arrives with slice 9 (11.5).
10. **[Later]** Self-hosted Anki sync server as an optional later route.
11. **[Later]** Bringing the mining deck and the Animal Crossing deck into the known set later. A deck is one line in `known_word_decks`, and a new note type also needs a `note_types` entry (6.5, 10).
12. **[Resolved]** Resolved in Draft 15: the entry prompt orders entries as common first, then entries where the typed form is the first-listed written form, then dictionary order (4.2). The suffix fallback for な and する is decided (4.2).
13. **[Resolved]** Resolved in Draft 9: no manual path for words with no dictionary entry (4.3). The add-on sentence action covers them (10, item 8).
14. **[Resolved]** Resolved in Draft 18: the `<phoneme>` test showed no pitch control with Nanami, and the tag controls only the reading (8).
15. **[Resolved]** Sections the Maika design document has and this one lacks. Resolved in Draft 13: the payload formats (4.4), the fields that stay the same between runs (5.4), recorded API responses for tests (14.6), configuration and secrets (11.7, 11.8), server deployment (11.8), backups and migrations (11.9), the done-when list for each slice (14.3), and `CLAUDE.md` (Appendix A). Resolved in Draft 14: slice-level tasks are decided in the chat at the start of each slice, and the document holds the ordered slices (14.3).
16. **[Resolved]** Resolved in Draft 18: Devonte reviewed the draft, and the starting list holds 41 words (6.5).
17. **[Later]** Grammar compliance: the checker verifies vocabulary only. Grammar errors (兄ともに) and constructions outside the list are found by review. Whether to add an automatic grammar check.
18. **[Later]** Known-word senses: the prompt's known list has no meanings, so a sentence can use a sense of a known word that Devonte has not learned. Accepted until it appears (6.5).
19. **[Resolved]** The 嘘をつく card has its Expression in kana. The first lookup does not match it, so the Expression is edited to 嘘をつく by hand before the browser button regenerates it; 19 notes of the export are in this state.
20. **[Resolved]** Resolved in Draft 9: the log layout is decided (12.2, 12.3).
21. **[Resolved]** Whether one speech synthesizer can serve concurrent threads: a burst test passed 60 calls from 5 threads on one shared synthesizer (8). Resolved in Draft 24: slice 4 has no clip-length check, decided 2026-12-22 (8).
22. **[Resolved]** Resolved in Draft 12: no crash recovery. A crashed run is redone from the beginning (12.5).
23. **[Resolved]** The window N is 14 as a setting (6.5). Resolved in Draft 16: an unwanted word that keeps appearing in sentences goes in `avoid_words.txt` (6.5).
24. **[Resolved]** Resolved in Draft 12: the architecture, the calls, the sentence action's checks, the summary dialog, the known-word sync, the info function, the recolor action, the build order, and the configuration layout are decided (10).
25. **[Resolved]** Resolved in Draft 10: the database has two tables, and settings live in `jido.toml` (11.2, 11.7).
26. **[Resolved]** Resolved in Draft 11: one voice for every card (8).
27. **[Build-time check]** To confirm when building the add-on: whether Edit → Undo reverses a batch of note edits made by an add-on, the Anki API for running network calls without freezing the interface, the function that opens a browser search from an add-on, and the exact note type names in the collection (the add-on config maps by exact name, and the combined note type search used in the sentence cleanup returned nothing on Devonte's collection), and the exact names of the menu entries (10). Also whether the progress window that `CollectionOp` shows blocks interaction with the other Anki windows while changes are applied, including in the moments before it appears (an own application-modal dialog serves otherwise), and whether the Browse editor has saved a note it has open before the final check reads it. Also whether an add-on can trigger Anki's backup, and whether Anki and AnkiMobile play a repaired audio file that Anki saved under a returned file name (10, item 6).
28. **[Build-time check]** To verify on Devonte's collection: that graduation from learning is logged with a positive interval (the known rule's assumption, 6.5), and that Change Note Type keeps review history on a converted card (Card Info on one converted card, 10, item 4).
29. **[Resolved]** Resolved in Draft 18: the add-on dialogs and menu layout are decided (10), and the defaults for subtitle and text import are recorded as tentative (13.2). They are revisited when that feature is designed.
30. **[Resolved]** Resolved in Draft 14: the rebuild lives in a new repository with the working name `jido-rebuild`, created when slice 1 starts. The design document lives at `docs/jido-design.md`, and the CI workflow runs ruff and pytest on every pull request (Appendix A). The resume link stays on `github.com/Voduu/jido` until the rebuild passes its slices. Then the old repository is renamed `jido-handwritten` and the rebuild is renamed `jido`, so the resume link lands on the rebuild. The old README gets a line pointing to the new repository, and the new README links back to the old one and states how the rebuild was made.
31. **[Resolved]** Resolved in Draft 15: timestamps are stored as UTC Unix seconds, and the `timezone` setting controls how times are shown (11.2, 11.7).
32. **[Later]** Anki collection backup to the server. Anki's automatic backups sit on the PC and exclude media. Two routes: the add-on copies Anki's newest backup to the server, or a file-sync tool copies Anki's `backups` and `collection.media` folders to an Unraid share. Never copy `collection.anki2` while Anki is open. The route is chosen at slice 9.
33. **[Resolved]** Resolved in Draft 17: the Stop hook, the deny and allow rules, Manual permission mode, the `/code-review` step before each pull request, and one `CLAUDE.md` are decided (14.7, Appendix A).
34. **[Build-time check]** The kanji block on the phone. The sample block was checked on the Anki preview on the PC (2026-12-13), and the phone check is open (9).
35. **[Resolved]** Removed with the kana fallback (Draft 20).
36. **[Resolved]** Removed with the kana fallback (Draft 20).
37. **[Later]** Stored pitch data that disagrees with Kanjium or with itself: 63 notes where the deck downstep differs from Kanjium's first number, 38 notes with a different stored reading, and 42 notes whose stored Pitch Type contradicts their own diagram (7, 14.3).
38. **[Later]** The first-attempt pass-rate comparison of the app's own prompt with the v4 results, at slice 7, once the vocabulary checker exists (6.13, 14.3). The words are Quartet 12 seed 2 and a new, saved draw of 30 Quartet 11 words, whose result is not directly comparable with v4 (Decided 2027-01-01). The v4 result of 30 of 30 comes from the prototype checker, so a drop can come from the checker and not from the prompt (14.3, Decided 2027-01-02).
39. **[Resolved]** Handling of a reply with `stop_reason` `max_tokens` and of many `invalid_json` replies. A cut-off reply counts as `invalid_json` and uses a retry (6.14). Repeated `invalid_json` ends when the attempts run out, with the keep order of 6.6 (Decided 2027-01-01).
40. **[Later]** An optional `.env` loader. Until then scripts read `ANTHROPIC_API_KEY` from the environment (14.6).
41. **[Later]** A random setting word chosen by the code, only if repeated scenes bother Devonte on real batches (6.13).
42. **[Resolved]** The CSS tidy of the note type. Resolved in Draft 26: a package with the cleaned CSS, imported over the existing Jido Model, replaced its CSS and created no second note type, run by hand 2026-12-22 (5.2, 5.3, 14.3 slice 5).
43. **[Accepted gap]** Two processes that migrate the same database at the same moment can collide. Only the server migrates (11.9) (Decided 2026-12-23).
44. **[Accepted gap]** Two migration files with the same number are not detected (11.9) (Decided 2026-12-23).
45. **[Resolved]** Resolved in Draft 30: a `max_tokens` above about 21,000 made the Anthropic SDK refuse a non-streaming call with a `ValueError`, which ended the run (an accepted gap since 2026-12-23). The SDK makes that size check only when the client has the default timeout, and `make_client` sets a timeout of 30 s (6.14), so the check no longer runs (Decided 2026-12-31). Checked 2026-12-31 offline with the pinned SDK (`anthropic==2.23.0`) and a fake transport: with a `max_tokens` of 30,000 the default client raised the `ValueError`, and the 30 s client sent the request. What remains: a call that waits more than 30 s without a response times out, is retried, and ends as an API error for that word, with empty sentence fields when no earlier attempt is kept and with the best earlier attempt kept otherwise (6.6 step 5, Decided 2027-01-01), and the run continues. At about 115 tokens per second this applies to a reply longer than about 3,450 tokens (estimate), which the default `max_tokens` of 2500 cannot produce. The settings loader sets no upper limit and needs none (11.7).
46. **[Accepted gap]** A process killed during an audio write can leave a `.tmp` file in the audio folder (8) (Decided 2026-12-23).
47. **[Accepted gap]** An API key that is set but invalid or revoked is not caught before the batch, because the slice 8 check only confirms that `ANTHROPIC_API_KEY` is set (14.3). Every word then logs `API error: 401 ...` under "No sentence", so the summary shows the cause. The audio steps still run for each word (Decided 2026-12-23). The loop ends at the first API error (6.6), so an invalid key costs one failed call for each word. If this becomes a problem, `generate_sentence` can let an authentication error end the run instead of logging it per word, a code change that is decided at slice 8 (Decided 2027-01-01).
48. **[Accepted gap]** A sentence made only of tags passes the reply reader (6.6) (Decided 2026-12-23).
49. **[Accepted gap]** An `OSError` from `write_audio` (for example a full disk) ends the run, and the attempt row of that word is not written (11.2) (Decided 2026-12-23).
50. **[Accepted gap]** A word entered twice with a する or な suffix is not counted as a repeat when one entry creates a card and the other is skipped (12.2). The created card logs the word without the suffix (勉強), and the skipped entry logs the typed text (勉強する), so each form counts once and no Repeats line prints. The skipped entry can come before or after the created one. Two entries of the same typed word that both find no match log the same text and are counted as a repeat. Only that summary line is affected, not the cards or the database rows. A fix would record the typed text on `WordRecord` for counting repeats, with a failing test first (Decided 2026-12-23).
51. **[Accepted gap]** The pool keeps every finished future until the server restarts. The futures hold text and paths, not audio, and the nightly restart for Appdata Backup clears them (11.5, 11.9) (Decided 2026-12-31).
52. **[Accepted gap]** Two encoding cases end with an unclear error. A `kanji_overrides.txt` saved in another encoding than UTF-8 stops the start with a plain `UnicodeDecodeError` that names neither the file nor the line, because the error with the file and the line number covers format errors only (9). A `user_input` whose text cannot be encoded as UTF-8 makes `/generate` fail with a 500 (`UnicodeEncodeError`). The Anthropic SDK raises the error before it sends the request, so no call is paid for. The sync route gives the same 500 for such text (11.5). Both are accepted, because Anki fields are ordinary UTF-8 text and Devonte edits the override file in a UTF-8 editor on Unraid (Decided 2027-01-01).

---

## 16. Attributions

- JMdict and KANJIDIC (Electronic Dictionary Research and Development Group), used under the EDRDG license. JMdict-simplified (scriptin) provides the JSON conversion used for lookup.
- Kanjium (mifunetoshiro): pitch accent data (`accents.txt`), CC BY-SA 4.0, attribution required. The project's README asks that its additions to the EDRDG data be credited, with this text or similar: "The pitch accent notation, verb particle data, phonetics, homonyms and other additions or modifications to EDICT, KANJIDIC or KRADFILE were provided by Uros O. through his free database."
- JmdictFurigana (Doublevil): furigana data, CC BY-SA 4.0.
- genanki (kerrickstaley): Anki package generation.
- Anthropic API: sentences.
- Microsoft Azure Cognitive Services: audio.
- KANJIDIC2 (EDRDG), through the JMdict-simplified JSON release: CC BY-SA 4.0, attribution required.
- Unofficial Jisho API (mistval): used by the reference implementation only.

---

## Appendix A. CLAUDE.md (Decided 2026-11-28)

The text below goes in the root of the rebuild repository. It follows the structure of the Maika `CLAUDE.md`. Its stack line names FastAPI, as the reference does.

```markdown
# CLAUDE.md

Instructions for Claude Code in this repository. The design is in
`docs/jido-design.md` and serves as the reference for behavior. Each
task comes in the prompt. Read the sections the prompt names before
writing code, and do that task. The design doc is long. Find a
section by its numbered heading with grep, then read that range
instead of the whole file.

## Project

Jido (自動) generates Anki Japanese vocabulary cards. This repository is
a from-scratch rebuild of the reference at github.com/Voduu/jido (commit
65acd37). The reference is read-only. Compare behavior with it. Its
layout is not copied. Stack: Python 3.12 or later, SQLite (WAL mode,
foreign keys on), FastAPI, Docker on Unraid.

## Before any task counts as finished

Run all three, and fix every failure:

    ruff check
    ruff format
    pytest

Run them from the activated `.venv`. The project does not use uv, so
do not use `uv run` (it creates a `uv.lock` file).

A Stop hook runs the same checks at the end of every turn. Fix every
failure it reports.

After a change to a shared part (the database module, the settings
loader, the lookup index, the checker), run the full suite. Report the
files changed, the test results, and any concern or question, so the
result can be reviewed.

## Git workflow

- `main` is protected. Work happens on a branch and reaches `main`
  through a pull request that passes CI.
- Branch names use a prefix and lowercase words joined by hyphens:
  `feature/`, `fix/`, `chore/` or `docs/`. One branch per concept.
- Commit messages are short imperative sentences ("Add suffix fallback").
  One commit holds one reviewed task. Do not commit or push unless the
  prompt asks for it.
- Before a pull request is opened, Devonte runs `/clear` and then
  `/code-review` in a fresh session. The findings he selects become
  ordinary tasks.

## Code conventions

- PEP 8 with 79-character lines. Comments and docstrings stay within 72
  characters (ruff rule W505). Relative imports within packages.
- Type hints on every function. Docstrings follow PEP 257 (tests are
  exempt).
- Named constants instead of magic numbers. Explicit code over compact
  code. Readable and explainable code is the goal: descriptive names,
  short functions, comments where the reason is not visible.
- Core code never calls `input()`. Decisions go through the
  decision-request interface (design doc 4.4).
- The shared code (`jido.resolution`, later `db`, `audio`, `export`
  and `runlog`) gets no new imports of the Japanese-specific code
  (`jido.kana` and `jido.lookup`, later also `jido.cards` and
  `jido.sentences`).
  `tests/unit/test_import_boundary.py` enforces this and lists the
  seven imports that exist today in its allowlist. A new top-level
  package or module under `src/jido` goes into the matching group in
  that test's constants.
- Make only the changes that were requested. Report anything else that
  looks worth changing and wait for a decision.
- Answer a question directly before proposing a solution.

## Data conventions

- Anki note IDs are INTEGER columns. Timestamps are UTC Unix seconds.
- Settings live in `jido.toml` (design doc 11.7). The data folder is read from
  the environment variable `JIDO_DATA_DIR`, with `./data` as the default in
  development (design doc 11.10), and `data/` is listed in `.gitignore`.
- Migrations are numbered SQL files in `migrations/`, and the version
  number lives in `PRAGMA user_version`. Before applying one, the server
  makes a backup with SQLite's backup function
  (`sqlite3.Connection.backup`). A plain file copy of a live database is
  never used, because WAL mode keeps recent writes in a separate file.

## Testing

- Tests live in `tests/unit`, `tests/db` and `tests/integration`. Saved
  API replies and the pinned JMdict extract live in `tests/fixtures`.
  Only tests marked `live` call Anthropic or Azure, and they run by hand.
- Tests marked `full_dictionary` load the real data files (JMdict,
  JmdictFurigana, accents.txt, KANJIDIC2) and run by hand with
  `pytest -m full_dictionary`. A plain `pytest` run, and so the Stop
  hook, leaves out both `live` and `full_dictionary`.
- Functions that depend on time take `now` as an argument.
- Database tests use a fresh in-memory database built from all the
  migration files.
- A bug found later gets a failing test first, then the fix.
- The code that needs thorough tests: lookup and matching (4.2), the
  duplicate check (4.6), the vocabulary checker (6.6), the color
  function (6.9), reading conversion (6.5), migrations, the settings
  loader, and anything that deletes data (the known-word sync).
- Claude Code writes the tests for the code it writes. They are
  thorough and solid: each rule in the design gets tests for normal
  cases, edge cases and failures. Devonte reads them and learns from
  them, and their thoroughness has priority over keeping them short.

## Secrets and data

Never commit `.env`, the database, backups, card audio files or the
hand-edited files (`known_grammar.txt` contains textbook text). The
one exception for audio: the saved test clips in
`tests/fixtures/audio/` are committed (design doc 14.6). Never print
or log an API key.
```
