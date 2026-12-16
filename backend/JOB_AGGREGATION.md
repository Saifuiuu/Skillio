# Automatic job aggregation

The backend runs all enabled company sources once at startup in a background
thread, then at **01:00, 07:00, 13:00 and 21:00 Asia/Karachi**. Startup runs
have a configurable cooldown (10 minutes by default). A database lock prevents
overlapping runs across workers, and scheduled claims are unique per time slot.
The admin page continues to support a manual “run now” request.

Configure these environment variables in `backend/.env`:

```dotenv
AGGREGATION_RUN_ON_STARTUP=true
AGGREGATION_SCHEDULER_ENABLED=true
AGGREGATION_STARTUP_COOLDOWN_MINUTES=10
```

Set either boolean to `false` to disable startup or scheduled runs independently.
APScheduler uses one instance per time slot, coalesces missed executions, and
allows a one-hour misfire grace period.

Company source definitions live in `backend/config/job_sources.json`; records
are synchronized to the database at run time. The preconfigured sources are
Devsinc (Workable account `devsinc-17`), VentureDive (JazzHR subdomain
`venturedive`), Folio3 (HTML careers listing with sitemap fallback), Arbisoft
(Hirestream/Playwright), 10Pearls (Greenhouse with Karachi-page Playwright
fallback), and Contour Software (Playwright). Systems Limited is excluded
because its `robots.txt` disallows all agents.

Sources use an ordered adapter fallback chain: ATS APIs, JazzHR, JSON-LD,
HTML listing, captured XHR JSON, then Playwright. Missing ATS board/account
identifiers are resolved from careers-page links, iframes, and scripts when
possible, then saved to the source record in the database—not written back to
the JSON catalog. Playwright can capture job-like JSON responses and persist a
validated endpoint/mapping for later runs. Unresolved or blocked sources are
marked for attention in the admin run history; one source failure does not stop
the remaining sources.

Every non-API adapter checks `robots.txt`; a disallowed path is skipped and
reported as `blocked_by_robots`. Sources pause after three consecutive failed
runs. Successful complete snapshots drive the existing daily deactivation
check. Retries use exponential backoff with jitter, and imported listings are
validated, deduplicated, and filtered to IT-domain roles.

The backend deployment needs the database migration that changes each scheduled
claim from one-per-day to one-per-slot:

```text
alembic upgrade head
```

Restart the backend after applying migrations and setting the environment
flags. Run and source details, adapter selection, job counts, failures, and the
next scheduled time are visible in Admin → Job aggregation. Candidates apply
on the original company site. Do not guess ATS identifiers or copy credentials
embedded in third-party websites.
