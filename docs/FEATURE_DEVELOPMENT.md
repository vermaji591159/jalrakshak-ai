# Developing JalRakshak features

## Local workflow

1. Start the backend and frontend using the commands in the README.
2. Add backend API contracts in `backend/app/schemas`, routes in `backend/app/api`, and calculation or data logic in `backend/app/engine` or `backend/app/pipeline` as appropriate.
3. Add typed API calls in `frontend/src/services/api.ts` and views in `frontend/src/views`. Keep district selection and shared state consistent with `frontend/src/context/AppContext.tsx`.
4. Include regression tests for complete, partial and missing data. Preserve genuine zero values, expose coverage and source information, and prevent stale district responses from replacing the current selection.
5. Run the checks below from the repository root.

```bash
cd backend
./venv/bin/python -m pytest -q
cd ../frontend
npm test
npm run build
cd ..
git diff --check
```

## Current baseline

The verified baseline has 264 passing backend tests and 53 passing frontend tests. The frontend build passes. Four React update warnings remain in the scientific uploads tests, and two expected backend test warnings remain. Use `backend/venv` for the existing working Python environment. The old `backend/.venv` is incomplete after the workspace move.

The rainfall history is cached representative-point data. Multi-year views use monthly aggregation and display partial-history notices when needed. Consult `docs/RELIABILITY_VERIFICATION_REPORT.md` for details.

Keep changes local until they have been reviewed. No deployment is needed for feature development.
