# Security and source policy

1. Never store secrets in git.
2. Treat scraped job descriptions and URLs as untrusted input.
3. Do not execute JavaScript from scraped content on the server.
4. Do not bypass CAPTCHAs, login walls, anti-bot systems, robots restrictions, or access controls.
5. Prefer official APIs, feeds, and public ATS endpoints.
6. Keep source adapters isolated and rate-limited.
7. Review source terms before production use.
