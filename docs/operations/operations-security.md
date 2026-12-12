# Security

**Version:** 3.0
**Last Updated:** 2026-12-12
**Status:** current state; no access control is implemented

## Current state

The services have no access control of their own, and some are published to the internet.

Published hostnames (`production/cloudflare/tunnels.yml`, the source of truth for the tunnel ingress;
the deployed ingress is managed by Cloudflare and can differ from the file until it is applied):

| Hostname | Reaches | Authentication in the service |
|---|---|---|
| `api.indicagent.com` | API on port 8000 | none on any route |
| `dash.indicagent.com`, `indicagent.com`, `www.indicagent.com` | dashboard on port 3000 | none |
| `grafana.indicagent.com` | Grafana on port 3001 | Grafana login; compose sets the default admin credentials |
| `prom.indicagent.com` | Prometheus on port 9090 | none |
| `alert.indicagent.com` | Alertmanager on port 9093 | none |
| `ssh1.indicagent.com`, `ssh2.indicagent.com` | sshd on each server | SSH |

Whether Cloudflare Access fronts the web hostnames is not configured in this repo. It is an open
owner item: `docs/operations/owner-action-sheet.md`, item 20.

On the LAN, the container ports and the API and dashboard listen on all interfaces, among them
PostgreSQL (5432), Redpanda (19092 and 9644), Grafana (3001), Prometheus (9090) and the API (8000).
`ufw` is not enabled on ubuntu1. PostgreSQL uses the default password set in
`production/docker-compose.yml`. Services run as one user.

## Not implemented

API keys and role-based access, managed secrets, TLS between services and audit logging of changes.
None exists in the code. Design them when the owner rules on item 20.
