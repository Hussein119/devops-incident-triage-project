# Incident triage client

React board for the FastAPI incident triage app.

```bash
npm install
npm run build
```

`uv run python start.py` serves `client/dist` at http://127.0.0.1:8000.

For live UI work, start the API first, then:

```bash
npm run dev
```

Vite proxies API routes to http://127.0.0.1:8000.
