# StorePulse pre-demo checklist

## Rehearse the connected workflow

- [ ] Start FastAPI and the frontend using README.md. Check /api/v1/health and sign in. For a rehearsal, run npm run build followed by npm run start inside storepulse/frontend.
- [ ] Open Overview once before presenting. Check volumes against health and confirm 26 weeks load. In-memory reads expire after 30 seconds, directory lookups after five minutes. Reload to clear the browser cache. The existing backend breakdown cache lasts up to 60 seconds.
- [ ] Open Store Intelligence, filter by region, inspect a store and open its history.
- [ ] Filter Feedback Explorer by week, severity and actionability. Compare the final full week against Reports.
- [ ] Open Critical Issues, inspect an emerging flag and expand evidence. Show the read-only Action Center and the weekly JSON export.
- [ ] Test slow-network retries, phone layout, logout and a different account. Use only authorized demo accounts.

## Before claiming a complete platform

- [ ] **Live prediction is blocked locally.** Windows Application Control denied the scikit-learn _target_encoder_fast extension while loading the model. Ask the system administrator for an approved runtime. Model file presence alone does not verify inference. Test the authenticated /dashboard/submit-feedback preview and confirm a successful POST /api/v1/ml/predict before adding it to the sidebar. It sends text only and saves nothing.
- [ ] Backend team to implement persistent submission with store and channel, independent from historical imports.
- [ ] AI team to provide sentiment, urgency, historical detection baselines and approved store health calculations. Do not substitute ratings or prior-week changes.
- [ ] AI and backend teams to provide evidence-backed recommendations, assignment, ownership, pending/resolved states and resolution history. The current queue contains the top 100 actionable records.
- [ ] Backend team to enforce manager store permissions, including aggregate responses. A frontend filter is not authorization.
- [ ] Verify full-day end dates on existing weekly APIs. Add complete regional comparisons and one-page regional exports with ranked issues and quotes. Current weekly JSON covers all stores.
- [ ] Repeat the browser walkthrough with the release build and remove any unsupported claims from slides.
