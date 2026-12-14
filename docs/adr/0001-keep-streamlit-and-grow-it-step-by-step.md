# ADR-0001: Keep Streamlit and grow it step by step instead of rewriting the frontend

**Date**: 2026-12-12
**Status**: superseded by [ADR-0003](0003-replace-streamlit-with-server-rendered-pages.md) (its three steps are done; step 3 amended by [ADR-0002](0002-host-the-container-on-a-vps-instead-of-cloud-run.md))
**Deciders**: Joel León (jlbou)

## Context

The product goal is a public web app that people come back to. Streamlit limits what comes later: user accounts, share links, design control and own domain. The analysis logic in `utils/` has no Streamlit imports, so it could move behind an API. But today nobody uses the app yet, nothing measures return visits, and work happens without a fixed schedule. The public app is also linked from a live job application, so it must stay stable. Real inputs are large: 40 MB / 90 columns (Airbnb Barcelona).

## Decision

We keep Streamlit as the product and grow it in small steps that each ship on their own:

1. Interactive charts with Vega-Lite inside Streamlit (`st.vega_lite_chart`). The chart specs are plain JSON, so they carry over to any future frontend.
2. Measure usage (analytics) to learn whether people come back.
3. Own domain: run the same Streamlit app in a Docker container on Google Cloud Run, because Streamlit Community Cloud only offers `*.streamlit.app` subdomains. *(2026-12-13: moved to a VPS, see ADR-0002.)*

A separate API (FastAPI) and a new frontend (React) wait until real users ask for something Streamlit cannot do.

## Alternatives Considered

### FastAPI backend + React/TypeScript frontend + Vega-Lite on Cloud Run, now
- **Pros**: full design control, natural home for accounts and share links, interactive charts.
- **Cons**: rewrites every screen and chart before any user benefit; a TypeScript codebase the maintainer cannot easily debug; two toolchains (Python and Node).
- **Why not**: a frontend cannot fix retention that nobody measures yet, and an irregular schedule makes a half-finished rewrite the likeliest outcome. Reviewed by a four-voice council (2026-12-12); all three independent voices rejected doing it now.

### Analysis in the browser (Pyodide)
- **Pros**: free static hosting; data never leaves the user's computer.
- **Cons**: ~15 MB first load; harder path to accounts and share links.
- **Why not**: slow first impression, and it does not remove the need for a backend later.

### Other hosts for a backend (Vercel, Render free tier)
- **Pros**: simple, familiar (Vercel).
- **Cons**: Vercel functions accept 4.5 MB request bodies by default; Render's free tier sleeps after 15 min idle, takes about a minute to wake and has 512 MB RAM.
- **Why not**: both fail with the real 40 MB inputs or with a good first impression. Cloud Run stays the choice for when a container is needed.

## Consequences

### Positive
- Each step is useful on its own and can be paused at any time without leaving anything broken.
- The work stays in Python, where the maintainer is strongest; Docker and Cloud Run (step 3) are still learned.
- Vega-Lite specs and the container are reusable if a React frontend comes later.

### Negative
- Streamlit's limits stay for now: URLs, page layout and session handling make share links and accounts more awkward.
- The PRD order changes: share links move after steps 1–3.

### Risks
- **Streamlit becomes the blocker for share links or accounts.** Mitigation: `utils/` stays free of Streamlit, so a FastAPI layer can be added when needed without touching the analysis code.
- **Cloud Run costs or abuse (step 3).** Mitigation: before going live, a budget alert, `max-instances`, a request size limit and rate limiting.
- **Breaking the public app during the job application.** Mitigation: only small, tested changes until the process ends; step 3 starts on a separate URL and replaces the current one only when it works.
