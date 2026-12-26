# Security

**Version:** 4.0
**Last Updated:** 2026-12-26
**Status:** current

## Where the access state is recorded

This repository is public, so what is exposed, what is unprotected and the steps to fix it are not
written here (CLAUDE.md, Security). They are in `logs/lead/security-access-state.md`, which is
gitignored and on the primary only. The open owner step is item 20 of
`docs/operations/owner-action-sheet.md` (todo 833).

## Where each piece lives

- Tunnel ingress: `production/cloudflare/tunnels.yml`, applied with
  `scripts/ops/cloudflare/apply_tunnel_ingress.py`. Always name the tunnel; without a name every
  tunnel is overwritten.
- Secrets: `.env` and `production/.env`, mode 600, never committed. Names only in `.env.example`;
  code reads them through `src/config/Settings`.
- Outgoing-commit scan: `tools/check_secrets.py`, part of `tools/lint_env_check.sh`.
