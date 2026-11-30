"""db_contention.py - the heavy-slot guard's database probe (todo 706): busy foreign backends.

A heavy job's process-name guard (`heavy_job_live`, scripts/ops/guarded_run_common.sh) cannot see
another session's database load: on 2026-11-29 a niced, read-only replay passed it and its
canonical_bar_lineage reads contended with an IC sweep dry run inside Postgres. That replay ran
thousands of short reads per report, each well under any query-age threshold, so the probe judges
load, not one query's age. It samples pg_stat_activity once a second for
`infra.run_guarded.db_contention.window_s` seconds. A client backend counts as busy when its
session is older than `infra.run_guarded.db_contention.min_session_age_s` and it is active in at
least `infra.run_guarded.db_contention.busy_share` of the samples. One long query and a chunked
reader both qualify; an idle pool, a LISTEN connection or a dashboard's short polls do not. Only
client backends are seen (walsenders, autovacuum and the TimescaleDB workers are not), and an idle
transaction holding an old snapshot is not load, so it does not count. The probe exits 1 when more
busy backends are foreign than `infra.run_guarded.db_contention.max_foreign_backends` allows, and
prints each one (pid, client, busy samples, session age, query head).

Which backends are the job's own. A backend carries no client pid, and through the Docker proxy
its client address and port are the proxy's, so a backend cannot be mapped to a local process
(and asyncpg ignores PGAPPNAME, so the job's connections carry no tag). The count is therefore
bounded, not mapped: the job's backends cannot outnumber its processes' established sockets to the
database port, so

    foreign >= busy - own_sockets

`--own-pgid` names the job's process group (the watchdog passes it); its sockets are read from
/proc. At a launch preflight no job runs yet, own_sockets is 0 and the count is exact. The bound
never counts one of the job's own backends as foreign; it can under-count foreign ones while the
job holds idle connections, so the watchdog's warning is a floor. The probe's own backend is
excluded by pg_backend_pid().

    .venv/bin/python -m scripts.ops.db_contention [--own-pgid PGID]

It prints the window settings and every backend active in any sample with its share on every run
(the watcher logs it, the evidence for calibrating busy_share at the 2026-12-27 retro). The bound
assumes the job's database clients stay in its process group: a ProcessPoolExecutor child does, a
child that calls setsid would not (its sockets would be uncounted and its backends read as foreign).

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

from services.batch_support.db import load_apr_dict_async  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.core.database_manager import connect_with_codecs  # noqa: E402

_KEY = "infra.run_guarded.db_contention."
APR_KEYS = tuple(
    _KEY + name for name in ("min_session_age_s", "window_s", "busy_share", "max_foreign_backends")
)
QUERY_HEAD = 80
_TCP_ESTABLISHED = "01"

_SAMPLE_SQL = """
SELECT pid, backend_start, state, usename, application_name, host(client_addr) AS client_addr,
       client_port, extract(epoch FROM now() - backend_start)::float8 AS session_s, query
FROM pg_stat_activity
WHERE backend_type = 'client backend' AND pid <> pg_backend_pid()
  AND backend_start < now() - make_interval(secs => $1)
"""


@dataclass(frozen=True)
class Params:
    min_session_age_s: float
    window_s: int
    busy_share: float
    max_foreign: int

    @classmethod
    def from_apr(cls, apr: Mapping[str, str]) -> Params:
        missing = sorted(set(APR_KEYS) - apr.keys())
        if missing:
            raise LookupError(f"APR keys not seeded: {missing}")
        age, window, share, most = (apr[k] for k in APR_KEYS)
        return cls(float(age), int(window), float(share), int(most))


@dataclass(frozen=True)
class Busy:
    """A backend active in `active` of `samples` samples; `row` is its last active sample."""

    row: Mapping[str, Any]
    active: int
    samples: int


def candidates(samples: Sequence[Sequence[Mapping[str, Any]]]) -> list[Busy]:
    """Every backend active in at least one sample, oldest session first: the probe logs them all,
    with their shares, so the busy_share threshold can be calibrated on evidence. A backend is keyed
    by (pid, backend_start), so a reused pid is a new backend."""
    active: dict[tuple[Any, Any], int] = {}
    last: dict[tuple[Any, Any], Mapping[str, Any]] = {}
    for sample in samples:
        for row in sample:
            if row["state"] == "active":
                key = (row["pid"], row["backend_start"])
                active[key] = active.get(key, 0) + 1
                last[key] = row
    found = [Busy(last[k], c, len(samples)) for k, c in active.items()]
    return sorted(found, key=lambda b: b.row["backend_start"])


def busy_backends(found: Sequence[Busy], share: float) -> list[Busy]:
    """The candidates active in at least `share` of the samples."""
    return [b for b in found if b.active >= share * b.samples]


@dataclass(frozen=True)
class Verdict:
    busy: int
    own_sockets: int
    max_foreign: int

    @property
    def foreign_floor(self) -> int:
        """At least this many of the busy backends are not the job's."""
        return max(self.busy - self.own_sockets, 0)

    @property
    def over(self) -> bool:
        return self.foreign_floor > self.max_foreign


def describe(b: Busy, share: float) -> str:
    """One candidate: pid, client, active samples and share, busy or not, session age, query head."""
    row = b.row
    client = row["application_name"] or f"{row['client_addr']}:{row['client_port']}"
    head = " ".join(str(row["query"]).split())[:QUERY_HEAD]
    kind = "busy" if b.active >= share * b.samples else "below"
    return (
        f"pid {row['pid']} ({row['usename']}, {client}) active {b.active}/{b.samples} "
        f"({b.active / b.samples:.0%}, {kind}), session {row['session_s']:.0f}s: {head}"
    )


def report(verdict: Verdict, found: Sequence[Busy], params: Params) -> str:
    """The window settings and the bound, then every candidate (printed on every run)."""
    lines = [
        f"{verdict.busy} client backends busy (active in {params.busy_share:.0%} of "
        f"{params.window_s} 1 s samples, session over {params.min_session_age_s:.0f}s), the job "
        f"holds {verdict.own_sockets} database sockets: at least {verdict.foreign_floor} "
        f"foreign, allowed {verdict.max_foreign}; {len(found)} active in any sample"
    ]
    lines += [describe(b, params.busy_share) for b in found]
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
    """Inodes of established TCP sockets to `port` in the process's network namespace (one table
    per namespace, so the caller reads it once per namespace)."""
    found: set[str] = set()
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


def _net_namespace(pid: int, proc: Path) -> str:
    try:
        return os.readlink(proc / str(pid) / "ns" / "net")
    except OSError:  # unreadable or absent: read this pid's own table
        return f"pid:{pid}"


def own_db_sockets(pgid: int, port: int, proc: Path = Path("/proc")) -> int:
    """Established sockets to the database port held by the process group's processes."""
    held: set[str] = set()
    tables: dict[str, set[str]] = {}
    for pid in _pgid_pids(pgid, proc):
        inodes = _socket_inodes(pid, proc)
        if not inodes:
            continue
        namespace = _net_namespace(pid, proc)
        if namespace not in tables:
            tables[namespace] = _db_socket_inodes(pid, port, proc)
        held |= inodes & tables[namespace]
    return len(held)


async def _read(dsn: str) -> tuple[Params, list[list[Mapping[str, Any]]]]:
    """The APR values and `window_s` samples of pg_stat_activity, one a second, on one
    connection."""
    conn = await connect_with_codecs(dsn)
    try:
        params = Params.from_apr(await load_apr_dict_async(conn, list(APR_KEYS)))
        samples = []
        for i in range(params.window_s):
            if i:
                await asyncio.sleep(1)
            rows = await conn.fetch(_SAMPLE_SQL, params.min_session_age_s)
            samples.append([dict(r) for r in rows])
        return params, samples
    finally:
        await conn.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--own-pgid", type=int, default=None, help="the job's process group")
    args = parser.parse_args(argv)
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    try:
        params, samples = asyncio.run(_read(dsn))
        port = urlsplit(dsn).port or 5432
        own = 0 if args.own_pgid is None else own_db_sockets(args.own_pgid, port)
    except Exception as error:  # the gate fails safe: a probe that cannot judge refuses
        print(f"db_contention cannot judge: {type(error).__name__}: {error}")
        return 2
    found = candidates(samples)
    verdict = Verdict(len(busy_backends(found, params.busy_share)), own, params.max_foreign)
    print(report(verdict, found, params))
    return 1 if verdict.over else 0


if __name__ == "__main__":
    sys.exit(main())
