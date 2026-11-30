# Confirmed Saves And Rewards

`server.py` and `backend/server.py` remain mirrored. The Flask backend and Firebase
Realtime Database stay in place.

- `save_json` waits for Firebase acknowledgement before returning or publishing a
  new cached value. A failed acknowledgement returns an error. Profile updates use
  a users transaction to preserve other accounts and fields.
- Reward stock, the purchase receipt, coin validation, and border ownership commit
  together. The existing separate collections require a transaction at their common
  ancestor, the database root. This favors consistency over write throughput; it
  reads the full root. A larger installation should put the reward ledger and
  balances under a dedicated transaction subtree before increasing load.
- The client stores one opaque `requestId` per pending account/reward redemption.
  Network/server errors retain it for retries and reloads. Firebase stores its
  deterministic receipt ID. Replaying it returns the original result. Cancelling
  a receipt leaves a hidden tombstone so a late retry cannot charge again.
- Inventory edits send the revision from `GET /api/inventory` in `If-Match`.
  A changed revision returns 412 and preserves the editor draft. Refresh/discard
  before making a new edit. Older clients without a revision must refresh.
- The service worker caches the public application shell, never API/account
  responses. A new cache version removes prior API caches. Avatars retain their
  server-managed private HTTP cache.

## Startup And Hosting

`GET /api/health` reports process readiness and the deployed Render commit. It does
not check Firebase availability. The page sends one request before loading its JS;
there is no polling or keep-alive job. PDF libraries load only on PDF export, and
database collections load when needed instead of ten startup prefetches.
Gunicorn starts the attendance reconciler in `post_worker_init`, after the app
module finishes importing. Local `python server.py` starts it explicitly. This
avoids background credential refresh competing with application initialization.

Render Free still sleeps after 15 minutes without incoming traffic. A wake-up can
take about a minute even after reducing Python startup work. A paid compute plan
is needed to remove this inactivity sleep. Do not add a periodic GitHub ping job.
Official reference: https://render.com/docs/free

The scholarship workflow is manual-only. It does not run on a daily cron schedule.
`frontend/dist/version.json` exposes only Vercel's public commit SHA for deployment
verification; no credentials or environment contents are included.

## Verification

Run with the automatic attendance worker disabled for isolated tests:

```powershell
$env:ATTENDANCE_AUTO_TIMEOUT_WORKER = '0'
$env:PYTHONPATH = (Get-Location).Path
python backend/tests/reliability_api_checks.py
python backend/tests/performance_api_checks.py
python backend/tests/tracker_import_api_checks.py
python -m unittest discover -s backend/tests -p 'test_attendance*.py'
```

Browser fixtures: `frontend/scripts/verify-save-reliability.py` and
`frontend/scripts/verify-performance-flows.py`, using `SHORE_TEST_URL` for the
compiled preview. Tests intercept APIs and never redeem or modify production data.
