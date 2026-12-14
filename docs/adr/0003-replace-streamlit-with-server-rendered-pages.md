# ADR-0003: Replace the Streamlit UI with server-rendered pages

**Date**: 2026-12-14
**Status**: accepted
**Deciders**: Joel León (jlbou)
**Supersedes**: the "keep Streamlit" part of [ADR-0001](0001-keep-streamlit-and-grow-it-step-by-step.md) (its three steps are done)

## Context

The analysis code (loading, type inference, quality checks, Vega-Lite charts, HTML report) is plain Python with its own tests; share links and usage logging no longer depend on Streamlit. What still runs on Streamlit is the interactive page. Two problems remain that Streamlit can't solve:

- **Search and AI discovery (SEO/GEO).** The goal is that people looking for a CSV analysis tool find this one, through search engines and through AI assistants that cite web pages. A Streamlit page is built in the browser: crawlers receive an almost empty page that asks for JavaScript, with no real title, description, structured data or text to quote.
- **Look and structure.** In order of importance: it looks like a generic template, everything sits in one column with tabs, there is no landing page, every click reruns and flickers, and the widgets can't be styled.

Not a reason: the slowness felt after uploading is pandas on a slow VPS CPU (ADR-0002) and no UI stack changes it. Constraints: one VPS with 2 GB RAM and no extra budget; the code is written by an AI assistant and reviewed and deployed by one person; the Streamlit Community Cloud copy is linked from a CV already sent and must keep working until that application process ends; there are no real users yet.

## Decision

We move to pages rendered on the server, in two phases, both with Jinja2 templates so the design is written once:

1. **Product site, first.** A static, crawlable site at `csv.jlbou.dev` (landing page, guides, FAQ, an example report) with titles, descriptions, Open Graph, JSON-LD, sitemap, robots.txt and llms.txt, served by Caddy. The Streamlit tool moves to `csv.jlbou.dev/app` unchanged.
2. **The tool, second.** The interactive page is rebuilt as server-rendered HTML: FastAPI + Jinja2 + HTMX for partial updates + vega-embed for the existing Vega-Lite specs, reusing the analysis modules as they are. It replaces Streamlit at `/app` once it does everything the current tool does.

The visual design comes first, from mockups of two or three directions, and applies to both phases. English first; Spanish later, with `hreflang`. The Community Cloud copy is frozen (no new features) and retired when the CV no longer needs it.

## Alternatives Considered

### Keep Streamlit, polish it, add a static landing page (council recommendation)
- **Pros**: least work; one codebase; no state to manage by hand.
- **Cons**: the tool stays invisible to search engines and AI assistants; layout and widgets only partly fixable; CSS on Streamlit's internal class names breaks between releases.
- **Why not**: SEO/GEO is a goal and Streamlit can't serve crawlable pages. Its useful part, the static landing page first, is phase 1 of this decision.

### FastAPI JSON API + React/TypeScript single-page app
- **Pros**: the most flexible interface; a common industry stack.
- **Cons**: a second language and a JavaScript build toolchain to review; a single-page app also needs server rendering to be crawlable; frontend skills matter less for a data engineering career.
- **Why not**: more work and more risk for a worse SEO starting point.

### Leave everything as it is
- **Why not**: the site neither looks like a product nor can be found, which is the point of building it in public.

## Consequences

### Positive
- Crawlable pages with full control of titles, text, structured data and design.
- One template system and one language (Python) for site, tool and reports.
- Phase 1 is useful on its own, even if phase 2 is delayed.

### Negative
- Phase 2 is a rewrite of the interactive page, and Streamlit's per-session state (the uploaded data, the edited types) has to be handled by hand.
- Two copies of the tool exist for a while (the new one and the frozen Community Cloud one).

### Risks
- **Memory on a 2 GB server.** Mitigation: keep each analysis on disk (Parquet) instead of in memory, limit analyses running at once, delete them after a short time.
- **Slow pandas work blocking the server.** Mitigation: run it in a worker thread or process, never in the request handler itself.
- **Scope creep.** Mitigation: phase 2 v1 = the same features as today; new features only after the switch.
- **Breaking the public tool.** Mitigation: the new tool runs at a separate path until it matches the old one; then `/app` switches in one change that is easy to revert.
