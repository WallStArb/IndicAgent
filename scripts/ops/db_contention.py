"""db_contention.py - the heavy-slot guard's database probe (todo 706): long foreign backends.

A heavy job's process-name guard (`heavy_job_live`, scripts/ops/guarded_run_common.sh) cannot see
another session's long query: on 2026-11-29 a niced, read-only replay passed it and its
canonical_bar_lineage reads contended with an IC sweep dry run inside Postgres. This probe reads
pg_stat_activity: client backends in state active whose current query is older than
`infra.run_guarded.db_contention.min_query_age_s`. It exits 1 when more of them are foreign than
`infra.run_guarded.db_contention.max_foreign_backends` allows, and prints each one (pid, client,
age, query head).

Which backends are the job's own. A backend carries no client pid, and through the Docker proxy
its client address and port are the proxy's, so a backend cannot be mapped to a local process.
The count is therefore bounded, not mapped: the job's backends cannot outnumber its processes'
established sockets to the database port, so

    foreign >= long_active - own_sockets

`--own-pgid` names the job's process group (the watchdog passes it); its sockets are read from
/proc. At a launch preflight no job runs yet, own_sockets is 0 and the count is exact. The bound
never counts one of the job's own backends as foreign; it can under-count foreign ones while the
job holds idle connections, so the watchdog's warning is a floor. The probe's own backend is
excluded by pg_backend_pid().

    .venv/bin/python -m scripts.ops.db_contention [--own-pgid PGID]

Exit 0 clear, 1 over the threshold, 2 when it cannot judge (no database, a missing APR key): the
launch preflight refuses on any nonzero exit.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

project_root = Path(__file__).resolve().parents[2]
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.config.config_service import ConfigService  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import create_pool  # noqa: E402

MIN_AGE_KEY = "infra.run_guarded.db_contention.min_query_age_s"
MAX_FOREIGN_KEY = "infra.run_guarded.db_contention.max_foreign_backends"
QUERY_HEAD = 80
_TCP_ESTABLISHED = "01"

_LONG_ACTIVE_SQL = """
SELECT pid, usename, application_name, host(client_addr) AS client_addr, client_port,
       extract(epoch FROM now() - query_start)::float8 AS age_s, query
FROM pg_stat_activity
WHERE backend_type = 'client backend' AND state = 'active' AND pid <> pg_backend_pid()
  AND query_start < now() - make_interval(secs => $1)
ORDER BY query_start
"""


@dataclass(frozen=True)
class Verdict:
    long_active: int
    own_sockets: int
    max_foreign: int

    @property
    def foreign_floor(self) -> int:
        """At least this many of the long active backends are not the job's."""
        return max(self.long_active - self.own_sockets, 0)

    @property
    def over(self) -> bool:
        return self.foreign_floor > self.max_foreign


def describe(row: Mapping[str, Any]) -> str:
    """One backend: pid, client, age and the head of its query on one line."""
    client = row["application_name"] or f"{row['client_addr']}:{row['client_port']}"
    head = " ".join(str(row["query"]).split())[:QUERY_HEAD]
    return f"pid {row['pid']} ({row['usename']}, {client}) active {row['age_s']:.0f}s: {head}"


def report(verdict: Verdict, rows: Sequence[Mapping[str, Any]], min_age_s: float) -> str:
    """The refusal or warning text: the bound, then each long active backend."""
    lines = [
        f"{verdict.long_active} client backends active over {min_age_s:.0f}s, the job holds "
        f"{verdict.own_sockets} database sockets: at least {verdict.foreign_floor} foreign, "
        f"allowed {verdict.max_foreign}"
    ]
    lines += [describe(row) for row in rows]
    return "\n".join(lines)


def _pgid_pids(pgid: int, proc: Path) -> list[int]:
    """The live processes of the process group, from /proc/<pid>/stat (field 5)."""
    pids = []
    for entry in proc.iterdir():
        if not entry.name.isdigit():
            continue
        try:
            stat = (entry / "stat").read_text()
        except OSError:  # exited since the listing
            continue
        # comm (field 2) is parenthesised and may hold spaces; the fields after it split cleanly
        fields = stat[stat.rindex(")") + 2 :].split()
        if int(fields[2]) == pgid:
            pids.append(int(entry.name))
    return pids


def _socket_inodes(pid: int, proc: Path) -> set[str]:
    inodes = set()
    try:
        fds = list((proc / str(pid) / "fd").iterdir())
    except OSError:
        return inodes
    for fd in fds:
        try:
            target = os.readlink(fd)
        except OSError:
            continue
        if target.startswith("socket:["):
            inodes.add(target[len("socket:[") : -1])
    return inodes


def _db_socket_inodes(pid: int, port: int, proc: Path) -> set[str]:
    """Inodes of established TCP sockets to `port` in the process's network namespace."""
    found = set()
    for table in ("tcp", "tcp6"):
        try:
            lines = (proc / str(pid) / "net" / table).read_text().splitlines()[1:]
        except OSError:
            continue
        for line in lines:
            fields = line.split()
            remote_port = int(fields[2].rsplit(":", 1)[1], 16)
            if remote_port == port and fields[3] == _TCP_ESTABLISHED:
                found.add(fields[9])
    return found


def own_db_sockets(pgid: int, port: int, proc: Path = Path("/proc")) -> int:
    """Established sockets to the database port held by the process group's processes."""
    count = 0
    for pid in _pgid_pids(pgid, proc):
        count += len(_socket_inodes(pid, proc) & _db_socket_inodes(pid, port, proc))
    return count


async def _read(dsn: str) -> tuple[float, int, list[Mapping[str, Any]]]:
    pool = await create_pool(dsn, pool_name="db_contention", min_size=1, max_size=1)
    try:
        cfg = ConfigService(dsn, pool=pool)
        min_age_s = await cfg.get(MIN_AGE_KEY)
        max_foreign = await cfg.get(MAX_FOREIGN_KEY)
        if min_age_s is None or max_foreign is None:
            raise LookupError(f"APR keys {MIN_AGE_KEY} and {MAX_FOREIGN_KEY} must be seeded")
        async with pool.acquire() as conn:
            rows = [dict(r) for r in await conn.fetch(_LONG_ACTIVE_SQL, float(min_age_s))]
        return float(min_age_s), int(max_foreign), rows
    finally:
        await pool.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--own-pgid", type=int, default=None, help="the job's process group")
    args = parser.parse_args(argv)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    try:
        min_age_s, max_foreign, rows = asyncio.run(_read(dsn))
        port = urlsplit(dsn).port or 5432
        own = 0 if args.own_pgid is None else own_db_sockets(args.own_pgid, port)
    except Exception as error:  # the gate fails safe: a probe that cannot judge refuses
        print(f"db_contention cannot judge: {type(error).__name__}: {error}")
        return 2
    verdict = Verdict(len(rows), own, max_foreign)
    if verdict.over:
        print(report(verdict, rows, min_age_s))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
