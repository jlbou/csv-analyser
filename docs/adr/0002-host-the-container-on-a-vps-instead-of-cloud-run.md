# ADR-0002: Host the container on a VPS instead of Google Cloud Run

**Date**: 2026-12-13
**Status**: accepted
**Deciders**: Joel León (jlbou)
**Amends**: step 3 of [ADR-0001](0001-keep-streamlit-and-grow-it-step-by-step.md)

## Context

ADR-0001 step 3 (own domain) ran the Streamlit container on Google Cloud Run. It worked, but Cloud Run charges while a request is open, and an open Streamlit tab keeps a WebSocket request open: one forgotten tab can keep an instance billed all day. A spend cap (10 EUR/month) bounded the risk without removing it. Meanwhile a VPS (netcup VPS nano: 2 vCPU, 2 GB RAM, 60 GB disk) was already paid for every month and became free for this project. Measured on it, one CPU core is about 6 times slower than the development machine; the 43 MB Airbnb file took 25 s, and 13 s after optimising the code.

## Decision

We serve the app from the VPS at `csv.jlbou.dev`: the same Docker image, behind Caddy (automatic HTTPS), with Cloudflare for DNS. The Cloud Run service is deleted. Streamlit Community Cloud stays as a second, independent copy.

## Alternatives Considered

### Keep Cloud Run
- **Pros**: modern dedicated CPU (fastest option), scales and patches itself, already working.
- **Cons**: cost depends on how long tabs stay open, not on use; the cap stops the app when reached.
- **Why not**: a portfolio app should cost a fixed, known amount and never stop because of a bill.

### A bigger plan (netcup Root Server)
- **Pros**: dedicated cores; large files would be fast.
- **Cons**: a higher fixed price for an app with almost no users yet.
- **Why not**: not justified until real users bring large files. It stays the first option if they do.

### Streamlit Community Cloud only
- **Pros**: free, nothing to maintain.
- **Cons**: no own domain (`*.streamlit.app` only), sleeps when unused.
- **Why not**: the own domain is the point of step 3.

## Consequences

### Positive
- Fixed cost, no billing risk; 1.4 GB RAM for the app and no 32 MiB request limit from the platform (the app keeps 30 MB uploads anyway).
- Same container as before, so moving again (another VPS, Cloud Run) is a small change.
- Running a server end to end (SSH keys, firewall, Docker, reverse proxy, TLS) is part of the learning goal.

### Negative
- Large files are slow on this CPU (about 13 s for 43 MB).
- Maintenance is ours: OS updates (unattended-upgrades covers security patches), Docker, Caddy.
- One server, no automatic scaling or failover.

### Risks
- **The server is compromised.** Mitigation: SSH with keys only, no root login, `ufw` allowing only 22/80/443, the app listening on 127.0.0.1 behind Caddy, automatic security updates, nothing else on the server.
- **Many large uploads at once exhaust memory.** Mitigation: container memory limit (1.4 GB, 2 GB with swap) so only the app restarts, 30 MB upload limit, 2 GB swap.
- **The server goes down.** Mitigation: the Streamlit Community Cloud copy keeps working; the deploy steps are in `docs/deploy-vps.md`.
