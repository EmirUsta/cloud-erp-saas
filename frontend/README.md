# Frontend

Next.js 16 (App Router), React 19, TypeScript.

```bash
npm install
npm run dev
npm run build
```

The API base URL is read from the environment, see `lib/` and the root `.env.example`.

End-to-end tests live in `e2e/` and run with `npx playwright test`. They need the backend stack from the root `docker-compose.yml` and a seeded demo company (`backend/scripts/demo_hesap.py`).
