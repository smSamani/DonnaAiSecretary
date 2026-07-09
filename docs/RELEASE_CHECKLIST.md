# Release Checklist

## V3 Beta Release Readiness

- [x] All debug checks pass (`scripts/run_all_debug_checks.py`).
- [x] All beta acceptance criteria pass (`docs/BETA_ACCEPTANCE_REPORT.md`).
- [x] README updated.
- [x] CHANGELOG created.
- [x] `.env.example` complete.
- [x] Secret scan passes (`scripts/secret_scan.py`).
- [x] Local runbook exists (`docs/LOCAL_RUNBOOK.md`).
- [x] Production runbook exists (`docs/PRODUCTION_RUNBOOK.md`).
- [x] Backup docs exist (`docs/BACKUP_AND_RECOVERY.md`).
- [x] Known limitations documented (in `CHANGELOG.md` and `BETA_ACCEPTANCE_REPORT.md`).
- [x] Tag instruction written (below).

## Tag Instructions

When the release is approved, execute the following commands to tag and push the release:

```bash
git tag v3.0.0-beta.1
git push origin v3.0.0-beta.1
```
*(Do not run these automatically; await user explicit instruction).*
