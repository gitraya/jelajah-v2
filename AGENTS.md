# Jelajah agent guide

## Project map

- `backend/` is the Django REST Framework API and source of truth for data, permissions, and authentication.
- `frontend/` is the legacy V1 React app. It is frozen and no longer maintained.
- `frontend-v2/` is the active frontend and the only frontend that may be changed. It has real API wiring, CI typechecks and builds it, and it deploys via Coolify as a separate static site; it has no tests yet.
- `Trip` is the central domain object. It owns members and the itinerary, expenses, packing, and checklist data.

## Working rules

- Before changing a feature, trace its API, domain context, and UI together. Keep backend permissions and frontend role assumptions aligned.
- Preserve the existing domain boundaries. Put cross-domain behavior in shared infrastructure only when more than one domain owns it.
- **Frontend scope:** Treat `frontend/` as frozen reference code. Do not edit its source, tests, dependencies, or configuration. All frontend changes belong in `frontend-v2/`; use its `src/hooks/useApi.ts` and adapters for UI-specific data shapes.
- Keep V2 enums and labels aligned with backend `TextChoices` in `frontend-v2/src/config/index.ts`.
- Authentication uses JWT in HTTP-only cookies. Keep requests credentialed and preserve the existing refresh flow; do not move tokens into browser storage.
- Treat trip membership status and role checks as security boundaries. Enforce access in the backend, not only by hiding frontend controls.
- Keep changes scoped to the requested backend domain or `frontend-v2/`. If a task appears to require changing frozen V1, explain the blocker and ask before proceeding.

## Project references

- Read `CLAUDE.md` for the fuller architecture map, auth and email flows, deployment details, and development commands.
- Read the target app's README and nearby code before editing. Runtime scripts and config are authoritative for commands and dependencies.
- Backend domains are separate Django apps: `users`, `trips`, `itineraries`, `expenses`, `packing`, and `checklist`, plus the model-less `planner` app (AI trip planner via the Claude API).

## Completion

- For behavior changes, update the owning layer and any directly affected frontend/backend contract.
- Run only checks relevant to the change and available in the target app; report what ran and any checks that remain unverified.
- Do not add or run tests unless the user asks for tests or verification.
