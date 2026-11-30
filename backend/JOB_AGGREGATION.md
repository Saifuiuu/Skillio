# Daily job aggregation

The backend runs configured Greenhouse and Lever public-board adapters once per
Pakistan calendar day. When the backend starts, it runs immediately if no run
has claimed that date; subsequent runs begin at 03:00 PKT. A unique database
claim prevents duplicate daily runs when multiple API workers start together.

1. Apply the database migration with `alembic upgrade head`.
2. Set `AGGREGATION_SOURCES_JSON` in `backend/.env` to a JSON array of verified
   public boards. For example:

   ```dotenv
   AGGREGATION_SOURCES_JSON='[{"provider":"greenhouse","board":"acme","company_name":"Acme"}]'
   ```

   The supported providers are `greenhouse` and `lever`; configure no more than
   30 unique provider/board pairs. The adapter checks each provider's
   `robots.txt` before requesting listings. Leave the value as `[]` to disable
   scheduled source work, or set `AGGREGATION_SCHEDULER_ENABLED=false` to
   disable the scheduler entirely.
3. Restart the backend. Scheduled and manual runs appear in the admin
   aggregation history. Active external listings appear in the Browse Jobs
   preview and on the full aggregated-jobs page; candidates apply on the
   original company site.

Only add board identifiers verified from the company's public careers site or
an authorized provider feed. The current adapters do not import 10Pearls'
JazzHR/Resumator feed or Contour Software's careers page because neither has a
verified supported public board adapter here. Systems Limited's current
`robots.txt` disallows crawling its careers host, so it is intentionally
excluded. Do not copy credentials embedded in third-party websites into this
application.
