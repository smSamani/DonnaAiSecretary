# Security Policies

- Do not commit secrets.
- Uses `scripts/secret_scan.py` to verify no secrets are pushed.
- Use `.env.example` as a template for variables.
- Mark false positives with `# secret-allowlist`.
