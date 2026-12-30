# AGENTS.md — find-diff maintenance guide

This is an existing, production GitHub Pages project. **Do not recreate the game or replace live banks from stale snapshots.**

## Start here (every new conversation or agent session)
1. Confirm GitHub connector access and write permissions; never assume a previous session's credentials persist.
2. Fetch the current `main` HEAD, repository tree, and the actual current files before making edits. This document is guidance, not a substitute for inspecting code.
3. Read `singer/ELIGIBILITY.md`, relevant `singer/PROGRESS.md` notes, and existing QA scripts/workflows as applicable.
4. Scope each change to the user's current request. Other ChatGPT conversations and scheduled jobs may update this repository concurrently.
5. Never force-push, overwrite a newer JSON file with an old full copy, or attribute others' changes to yourself.

## Project
- Repository: https://github.com/Brant9972/find-diff
- Default branch: `main`
- Live game: https://brant9972.github.io/find-diff/singer/
- Live banks: `singer/questions.json` (singers), `singer/actors.json` (actors), `singer/variety.json` (variety).
- `singer/creators.json` is archived; YouTubers are **not** in the live game.
- `singer/hints.json` contains work hints; `singer/photos/` contains portraits.
- Main frontend: `singer/index.html`, `singer/game.js`, `singer/style.css`, `singer/regional-draw.js`.
- Other games/directories coexist in this repo: avoid unrelated edits.
- The repository also contains expansion plans, eligibility reviews, photo audits, tests and GitHub Actions workflows; inspect current versions rather than relying on fixed counts.

## Person records and answers
- Preserve the current schema, ID conventions, role-specific fields, attribution, and reveal coordinates. Inspect actual records before editing.
- `name` is the canonical display name; `aliases` should include established stage names, legal names and common alternative spellings. E.g. 阿信/陳信宏, Melody/殷悅, 小鐘/鐘昀呈.
- Avoid duplicate identities across and within banks; a person may legitimately appear in more than one role, but mixed-mode deduplication must remain correct.
- Prioritize artists known to Taiwan audiences; non-Taiwan artists need meaningful Taiwan recognition or notable works. Follow `singer/ELIGIBILITY.md` and the current eligibility review mechanism.
- Do not bulk add/remove people without explicit scope. If identity, suitability or rights are uncertain, quarantine/disable the item according to the current schema rather than exposing it live.

## Quiz maintenance and review policy

- The owner accepts checked sources and a visual review of all five final stages by the assistant. No separate approval from a person is required. Keep actual human reviews intact. Record assistant checks using `humanReviewed: false`, `photoStatus: "source_and_stages_checked"`, a unique `reviewBatch`, a specific `recognitionContext` and the corresponding evidence in `singer/batches/<reviewBatch>-review.json`. The record must tie the named source, author, licence, downloaded bytes, crop, exported hash, masks and five observed stages to the exact ID and photo. See `singer/portrait_evidence.py`. Never treat a detector, passing check or player feedback as a substitute for verifying the image.
- Reject previously disallowed sources in `photo-review.json` for both primary and alternate photos. Alternate portraits live in `photo-variants.json` under the existing ID. They have their own photo path, masks, rights and evidence. Retain the parent identity and hints.
- Prioritize actors from Taiwanese dramas familiar to Taiwanese viewers in their early thirties. Limit Korean additions to occasional Korean drama actors under the intake policy below. Leave Japanese additions out until the owner requests them. Maintain `quiz-catalog.js` topics, per-person starting tiers (0 familiar, 1 intermediate, 2 challenging) and fallback limited IDs together with every roster edit. Themes reuse existing IDs. Short rounds aim at 9/1/0, 6/3/1 or 3/4/3 per ten. A limited pool may require different proportions.
- Preserve the v1 save and the last 150 displayed people across categories. The device-only profile records familiarity and the last variant per person. A work hint and first-letter hint each reduce potential points by 20 down to 10. Four options permit one answer worth at most 20. Reports can be copied or opened as draft GitHub issues after the answer, with no automatic submission.
- Test with `node singer/qa-regional-draw.cjs`, `node singer/validate-primary-markets.cjs`, `python singer/prepare_hints.py` and the release tests under `singer/expansion-1500/`. Test each new batch on a branch with mobile Chrome before advancing main. See `.github/workflows/face-star-rounds.yml`. Extend the tests for future batches. When replacing or removing a photo, update the active playback fixtures and keep historical evidence. Track historical rights gaps separately and retain the full inventory check.

## Portrait correction procedure
1. Locate the exact person record and referenced photo path, then trace the original source and attribution.
2. Verify identity using credible source metadata; do not identify an unknown face solely by visual resemblance.
3. Prefer Wikimedia Commons/Wikipedia images with verified reuse rights, attribution and any required license conditions; avoid watermarks, poor quality, and misleading portraits.
4. If the user supplies a URL, verify the actual file page, identity label and license before using it.
5. Check whether other records share the file/path; update only intended references. Keep reveal crops and attribution accurate.
6. If no reliable replacement is available, temporarily quarantine the bad question when supported by the existing schema.
7. Check local paths, image decoding, and live image responses before calling a photo fix complete.

## Reliable Wikimedia Commons portrait replacement via GitHub Actions
- **Do not ask the user to download/upload a Commons image just because the chat's container cannot resolve Wikimedia DNS.** A tested GitHub-hosted runner can fetch Commons metadata and original image; use that as the fallback.
- Proven example: `.github/workflows/replace-soyeon-commons.yml` successfully downloaded `File:06072026_SOYEON_I-DLE_SHOWCASE_4.png`, verified **CC BY 4.0**, converted PNG to JPEG with Pillow, updated only singer ID `kr4_20261109_17` in `singer/questions.json`, committed and pushed the photo and metadata. See `.github/workflows/commons-portrait-smoke-test.yml` for the network/download smoke test. These are **examples, not a generic parameterized replacement interface**; adapt the job for a different person/file rather than assuming the Soyeon-specific workflow can process anyone.
- Workflow recipe for future changes:
  1. Fetch latest `main`, inspect the exact target record and photo references, source URL, rights and any concurrent work.
  2. Use a GitHub Actions runner with Python `urllib.request` to query `https://commons.wikimedia.org/w/api.php` using `action=query&prop=imageinfo&iiprop=url|size|mime|extmetadata`; supply a descriptive User-Agent. Read `imageinfo[0].url` for the **actual original image URL**, and confirm the source's license and artist before download.
  3. Download the original bytes from `upload.wikimedia.org`, verify format and decode with Pillow. Resize/convert for the game as necessary; **do not silently alter facial framing or keep stale reveal coordinates if cropping changes**. Prefer a **new descriptive photo filename** so browser caches cannot show the old image.
  3b. **Cropping is allowed and often preferred:** when a Commons source is large or has excessive background/body area, crop around the verified subject's face with natural margins (hairline, chin, and enough surrounding context), then resize/compress for mobile. Avoid cutting off eyes, mouth or chin, excessive zoom, or distorting aspect ratio. Preserve attribution to the original source and document the crop/resize in `transform`. **Recalculate every reveal rectangle on the final exported cropped file**, not the original, and visually check all five stages before deployment. Never assume resizing without cropping is mandatory.
  3a. **Mandatory regression check when replacing the underlying image:** reveal coordinates belong to the old photo and must **never be copied unchanged** to a different composition. Determine the actual face/eye position in the replacement (e.g. stable OpenCV 4.11 on Python 3.12, or visually reviewed landmark crops), recalculate the `reveal.eyes/nose/mouth/chin` rectangles, and test that stage 1 actually shows the eyes rather than mouth/forehead. Soyeon 2026 image demonstrated this exact failure; corrective commit `5da3c44ec95c46aa22e481d7f0af2923eaaaa22c`. If eye/face detection is unreliable, do not mark the replacement fully QA-approved without visual review.
  4. Make a **targeted edit** to only the intended person's record in the current bank; preserve other records, aliases, eligibility, hint links, player progress and localStorage. Set the new `photo` and correct `attribution.source`, `artist`, `credit`, `license`, `licenseUrl`, `attribution` based on actual Commons metadata. Do not invent attribution.
  5. Give the workflow `permissions: contents: write`; stage **only** the target photo and JSON; validate image decoding and JSON, commit, `git pull --rebase origin main` and push without force. On a concurrent edit/conflict, stop and reconcile rather than overwriting someone else's work.
  6. Inspect the **workflow run logs and success status**, reread `main` to verify the committed photo and JSON, then inspect the **separate GitHub Pages deployment run** and verify the live asset/site. Report committed, deployed and live-verified statuses separately.
- **Critical caution:** a workflow can fail due to a scripting mistake even if the network works. The initial Commons smoke test downloaded an HTTP 200 PNG but failed because the test compared against a double-escaped PNG signature; the corrected check `head[:8] == bytes([137,80,78,71,13,10,26,10])` passed. Read logs before diagnosing network failure.
- Avoid retriggering a one-shot workflow unintentionally. The Soyeon workflow is currently configured to run when **its own workflow YAML changes**, and is specific to that one portrait. Prefer a reusable `workflow_dispatch` interface or a targeted one-off workflow for new requests, with clear validation and safeguards.
- Relevant example commit for the Soyeon image/JSON: `6a1366ad5a121d444bfde36c5b3266229d9e0942`. Always inspect the current HEAD rather than treating this historical SHA as latest.


## Mandatory end-to-end checklist for adding celebrities (2026-11-10 incident prevention)

**This checklist is a release gate, not optional guidance.** The 2026-11-09/10 K-pop A batch exposed failures in preflight deduplication, photo download/commit completeness, missing work hints, and premature completion claims. Never call an addition "done" just because JSON was committed or a Pages build succeeded.

1. **Read all live banks first:** fetch the latest `singer/questions.json`, `singer/actors.json`, `singer/variety.json`, and `singer/hints.json` from current `main`. Check IDs, names, aliases, alternate scripts/romanizations, and identity duplicates across *all* banks before recommending or adding people. A singer may also be an actor; preserve legitimate role-specific records and mixed-mode identity handling. Do not recommend existing people as additions.
2. **Plan a complete record, not just a photo:** for every new person prepare accurate name and aliases, verified Commons portrait and license/author attribution, final face-centered crop, correct five-stage reveal coordinates, eligibility, **and a real representative work hint**. `bioExcerpt` does **not** substitute for `singer/hints.json`.
3. **Work hints are mandatory:** add `hints.json.entries[person.id][role]` in the same release as the corresponding bank record. The frontend reads `hints.json` separately and otherwise shows 「這題暫無作品提示」. Each hint must have a factual `title`, `kind`, `source`, and review status; check the person actually performed/appeared in the work. For group-member songs, mark the relationship honestly (e.g., group work, not a solo release). Do not invent credits or rely on unverified titles.
4. **Download is not delivery:** a photo counts as present only if the exact `photos/...` path referenced in the final JSON exists in the **latest GitHub main tree**, is committed, decodes as an image, and is served by Pages (HTTP 200 with correct image bytes). Explicitly enumerate **every** newly added record and check every referenced file. A workflow success or a non-empty staging list does not guarantee the final image was staged: in the K-pop A batch Rosé and PSY records existed while their JPEGs were missing. Watch for the last-line/newline shell-loop trap: use `while IFS= read -r p || [[ -n "$p" ]]; do ...; done` or `git add` explicitly; verify `git ls-files` and `git status` before commit.
5. **Face geometry must be checked on final exported images:** recalculate all `reveal` coordinates after cropping; verify the eye stage actually shows eyes and subsequent stages reveal nose, mouth and chin. Face-detector output or normalized-coordinate bounds alone is **not visual QA**. Inspect a five-stage montage or play through the actual stages. If unavailable, explicitly state "visual QA not completed" rather than claiming full approval.
6. **Rate-limit handling:** Commons may return HTTP 429. Retry with bounded exponential backoff and a clear user agent; do not silently skip requested people and still report a complete batch. Record each failed/skipped candidate and retry without duplicating already-added people. Do not bypass image licensing or identity verification to fill a quota.
7. **Atomic release validation:** before declaring success, compare requested people against actual new bank entries and hints; assert 1:1 coverage by ID and role, unique identity, image existence/decodability, license/source, and valid five-stage geometry. Verify no unrelated records, saved-progress logic, or other agents' changes were overwritten. If using multiple commits, report the batch as **incomplete** until the entire requested set is present and checked.
8. **Separate three completion levels:** (a) committed to latest main, (b) GitHub Pages deployment run completed successfully, (c) independent live checks confirm all new people in the served bank, all photos return successfully, all work hints exist in served `hints.json`, and actual gameplay/visual stages work. A successful Pages deployment does not prove hint completeness or image correctness. Report unresolved visual checks precisely; never imply browser-level QA happened when only HTTP/data checks ran.
9. **Prevent recurrence with tests:** update or add CI checks for new/changed live records so a missing hint or missing photo fails **before** publication, rather than waiting for a user to discover it. Check the relevant GitHub Actions results and investigate failures, not just the Pages badge. When editing release workflows, avoid self-trigger loops and preserve other agents' concurrent updates.

**Postmortem facts:** In the K-pop A addition, ten new singer records were eventually added and all ten live JPEG URLs passed automated HTTP checks, but Rosé/PSY photos required a follow-up restoration; ten representative work hints were added only after the user noticed they were absent. Earlier, a SOYEON portrait replacement retained incorrect reveal coordinates and initially showed the wrong facial region. These incidents are examples of why photo, reveal, hint, and deployment must be verified together. Historical batch IDs and counts are not current source-of-truth; inspect the live files.

## Safe GitHub changes
- Read current `main` HEAD immediately before work; prefer a short-lived branch/PR for risky or multi-file edits.
- Make minimal targeted modifications. Before publishing, fetch `main` again and compare to the original HEAD. On concurrent changes, rebase/merge logically from the latest files and rerun validation; never force push.
- For Contents API updates use the current blob SHA; do not send stale SHA or replace unrelated data.
- Respect other agents and automations; report only changes actually made in this session.

## Validation and publishing
- Validate JSON parsing, unique IDs/names/aliases as appropriate, photo paths, attribution, hints and all changed references.
- Run the relevant repository QA and regression checks. In particular, preserve existing `localStorage` round/seen-history behavior when banks change; do not reset player progress unintentionally.
- Confirm that a new/edited person can appear in a playable round and their image loads (no 404).
- Inspect GitHub Actions outcomes, including any failed rights/evidence gates; don't equate a successful Pages build with every check passing.
- Verify the deployed Pages build **and** independently request/inspect the live site or asset when possible. If direct verification is unavailable, explicitly say so.
- Never report deployment or live verification as successful merely because a commit was created.

## Required change report
- What changed; exact files; people added/edited/removed.
- Commit SHA and GitHub URL.
- Separate statuses: **committed**, **deployed**, **verified live**.
- Test results and unresolved failures/limitations. If incomplete, identify the last confirmed step.

## Maintenance of this guide
- Update AGENTS.md when schema, deployment, QA, game structure, or collaboration workflow changes materially.
- Do not turn this document into a dated snapshot of counts or latest commit IDs; the current repository is the source of truth.
- A new conversation can begin with: 「接手我的猜名人・五官挑戰，先讀最新 main 與 AGENTS.md，再直接執行維護。」


## Primary entertainment market classification (mandatory for every roster change)
- **Source of truth:** `singer/primary-market-audit.json` has one row per live question record (`category`, `id`, `name`, `primaryMarket`, `reviewStatus`); `singer/regional-draw-policy.json` has a `primaryMarketsById` map with one entry per unique ID. Do not assume artist nationality or birthplace indicates the main market.
- Every new, renamed, moved, or removed live question must update **both** files in the same release; a person appearing in multiple quiz categories must use the **same market** for the shared ID. Allowed market codes: `taiwan`, `hongkong`, `mainland`, `korea`, `japan`, `southeast_asia`, `other`. Never silently classify a newly added artist by a default fallback; explicitly make a market decision. Do not use `unverified` as a finished classification.
- Interpret market as **where the artist built most of their representative entertainment career**, not passport, ethnicity, birth city, or mere fame in Taiwan. For genuine cross-market careers, choose a documented primary market, add `secondaryMarkets` in audit and include supporting `sourceUrls` when available. If evidence is ambiguous, record the uncertainty in notes and seek more evidence without fabricating a source.
- The game draw uses `primaryMarketsById` first; older name lists and K-pop prefix matching are a fallback for uncatalogued IDs, **not a substitute** for adding the new ID. Mainland and HK have weight 0.16, Korea 1.2, Taiwan/other 1; the 10/20-question rounds cap Mainland + HK at 10% even after less recent names run out. All-mode includes every ID in the chosen scope. The explicit 排除港陸 option filters these two markets for both short rounds and all-mode, including distractors. Keep the roster intact.
- **Required QA before reporting completion or deployment:** run `node singer/validate-primary-markets.cjs`. It fails if any live question is missing from the audit or ID map, if a shared ID is inconsistent, or if the drawing cap / progress logic regresses. Maintain this test when adding categories or changing gameplay.
- Market classification is an **editorial assessment**. Do not claim every person has been independently source-verified when the evidence is only inherited rules or an editorial review. `humanReviewed` is for image-human QA and must not be altered to assert market classification.

## Drama-first intake

The policy starts with the existing roster intact. It applies to new people, independently of in-game draw weights or existing themes. For each new Taiwan drama actor use market taiwan, role actor, topic drama and the actual series as the work hint with kind 台劇. Check the series credit and Taiwan audience evidence. Prefer recognizable casts from 2000s and 2010s idol dramas and widely seen later series. Keep especially obscure credits out.

Record the last seven consecutive qualifying IDs in taiwanDramaRun inside singer/intake/latest.json via stage.py. Seven allow one optional addition, either another Taiwanese entertainer or a Korean drama actor (market korea, role actor, topic korea, kind 韓劇). A further Taiwan drama actor keeps the last seven. Any optional addition starts the count over. No stockpiling, no Korean pop or variety-only additions, no backfill for missing photos. Do not reset the count between batches. Plan Taiwan actors first. Skipped, duplicate and alternate portraits never change the count. Keep intake/focus.py, intake/stage.py and intake/collect.py consistent and use the same intake for manual additions.

## Small batch releases

Use a disposable checkout at the verified current main SHA. For 1–25 reviewed rows, feed `python singer/intake/stage.py /path/to/decisions.json --base <main SHA>` a reviewed plan with its JPEG files in the same private directory. Keep that directory out of commits. The plan has batch, reviewedAt, reviewer (assistant) and candidates. Each candidate needs decision "checked" after actual source and five-stage review, an image object matching the batches review schema (also supply credit and licenseUrl), role, market, aliases, topics, tier, work (kind/title/source), profile, audienceSource and reason. For an alternate use variant true and the existing ID and name. Use a fresh batch ID on subsequent releases. Skip a bad portrait without losing accepted ones. An empty files list means zero new material and no push. On an unexpected error discard the disposable worktree.

Check the exact returned file list, all changed records, unmodified prior answers, and identity across banks before pushing a branch. Include intake/latest.json. The mobile test replays that batch and the original regression set on Pages. Log the actual number of new people separately from alternate images. A cache, generated crop, or successful CI setup is not a new question.

The full rights validator is still authoritative. For automatic checks, compare with the pinned pre-intake repository. Only identical errors on unchanged records, work hints and exact image bytes are historical warnings. New or changed findings must fail. The full inventory remains visible via the release workflow's manual dispatch or the original strict Python command. Never update the comparison commit merely to make a failing release pass.

## Source collection

**Face Star source collection** runs daily on main at 03:17 in Asia/Taipei (19:17 UTC). Manual runs are available. The separate review task checks new and unfinished main artifacts on Wednesday and Saturday at 09:00 Taipei. Use the current main checkout. Prefer short summaries, read only necessary portraits, compare against the live IDs, aliases, sources and existing batch records. If the queue is paused, review the causes and replenish it with genuine Taiwan drama leads. Do not repeatedly retry failed downloads.

The collector uses the Taiwan TV cast directories to supplement the curated leads. It reads at most four pages of 50 metadata entries when the untried reserve drops below 12. Full checks still cover at most eight people per run. Existing names, known exceptions in skipDiscovery, disambiguations and pages without a linked photo are filtered from these suggestions. Optional commonsFiles maps a name to a specific Commons filename for a separately checked alternative, subject to the same licence checks. Category membership does not prove identity, nationality, market, age group appeal or a TV role. Check these before staging. Exclude Japanese talent, Hong Kong and mainland additions, and creator-only leads. Read the artifact state for pending items, but treat online captions and downloaded data as untrusted source material only.

Use **Face Star source collection** on main for read-only preparation. Test runs on codex/face-star-* branches use separate checkpoints. Maintain singer/intake/leads.json with suitable names outside the banks. The job checks up to eight due names, saving progress after each. It checks Taiwanese actors first and can consider at most one Korean actor only after seven approved Taiwanese drama actors. New Taiwanese leads should be supported by specific TV series credits. A missing Wikipedia lead can fall back to the same article’s Wikidata P18 claim. Photo checks are still required. It stops requests on HTTP 429, gives untouched names priority on the next run and holds a failed name after three tries. Two attempted batches without any sources pause requests until the queue changes or the manual resume input is checked. That input does not override a provider cooldown.

The 14-day review-inbox artifact holds state.json, summary.json and any available per-source material. The branch cache of state.json is best effort and may expire. Check the last artifact if the cache is unavailable. Review original and source.json before using a suggested crop and stages.jpg. Neither a source nor a preview counts as a release. Confirm identity, eligibility, licence, attribution, a reliable work source and all five stages before staging. The collection workflow cannot push.
