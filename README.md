# Midlands Digest

Phone-installable news digest: Richland County (all school and council districts), plus travel baseball and soccer for Columbia and Atlanta.

## Run it
1. Put this folder in a new GitHub repository.
2. Host it free on Cloudflare Pages or GitHub Pages (static site, no build step).
3. Add your `ANTHROPIC_API_KEY` as a repository secret.
4. The workflow in `.github/workflows/digest.yml` runs every morning and writes `data/pending.json`.
5. Approve it by renaming `pending.json` to `digest.json`. Set `AUTO_PUBLISH` to `"1"` in the workflow once you trust the output.

## Install on a phone
Open the site on the phone. Android shows an install button. On iPhone, tap Share, then Add to Home Screen.

## Before going live
- Every source in `pipeline/sources.json` came from a real search result but has not been test-fetched. Run the pipeline once, read the log for `skip` lines, and set `verified` to true for the ones that work. Check each site's terms for automated reading.
- The County Council source reads the first matching agenda PDF on the council page. Confirm it is the newest meeting.
- Richland One, Richland Two, Lexington-Richland 5, City of Columbia and Sheriff's domains come from general knowledge, not search results. Open each in a browser and confirm before trusting them.
- Readers choose a school district or Council district once in the app, and the choice is remembered on their phone.
- Replace the contact email in `build_digest.py`.
- Prefer official feeds and public pages. Summaries are in the AI's own words and link back to the original.
