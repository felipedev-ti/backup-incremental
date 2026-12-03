"""Command-line interface for incbackup."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .backup import BackupError, run_backup
from .compare import compare_snapshots
from .restore import restore_snapshot
from .verify import list_snapshots, verify_snapshot


def format_size(size: int) -> str:
    """Format a byte count for humans (for example 1.5 MiB)."""
    value = float(size)
    for unit in ("B", "KiB", "MiB"):
        if value < 1024:
            return f"{int(value)} B" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} GiB"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="incbackup",
        description="Incremental backup tool in pure Python (standard library only).",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    backup = commands.add_parser("backup", help="back up a folder (dry run unless --execute)")
    backup.add_argument("source", help="folder to back up")
    backup.add_argument("dest", help="backup destination")
    backup.add_argument("--execute", action="store_true", help="actually copy files")
    backup.add_argument(
        "--rehash",
        action="store_true",
        help="recompute every hash instead of reusing the previous snapshot's",
    )
    backup.add_argument(
        "--exclude",
        action="append",
        default=[],
        metavar="PATTERN",
        help='skip files or folders matching PATTERN, e.g. "*.tmp" (repeatable)',
    )

    listing = commands.add_parser("list", help="list the snapshots of a backup")
    listing.add_argument("dest", help="backup destination")

    verify = commands.add_parser("verify", help="check the integrity of a snapshot")
    verify.add_argument("dest", help="backup destination")
    verify.add_argument("--snapshot", help="snapshot name (default: newest)")

    diff = commands.add_parser("diff", help="show what changed between two snapshots")
    diff.add_argument("dest", help="backup destination")
    diff.add_argument("first", help="older snapshot name")
    diff.add_argument("second", help="newer snapshot name")

    restore = commands.add_parser(
        "restore", help="restore a snapshot (dry run unless --execute)"
    )
    restore.add_argument("dest", help="backup destination")
    restore.add_argument("target", help="folder to restore into")
    restore.add_argument("--snapshot", help="snapshot name (default: newest)")
    restore.add_argument("--execute", action="store_true", help="actually write files")

    return parser


def _cmd_backup(args: argparse.Namespace) -> int:
    report = run_backup(
        args.source,
        args.dest,
        execute=args.execute,
        rehash=args.rehash,
        exclude=tuple(args.exclude),
    )
    diff = report.diff
    if report.snapshot is None:
        print("Nothing changed since the last snapshot. No new snapshot created.")
        return 0
    print(
        f"Added: {len(diff.added)}  Modified: {len(diff.modified)}  "
        f"Deleted: {len(diff.deleted)}  Unchanged: {len(diff.unchanged)}"
    )
    if report.dry_run:
        print(
            f"Would copy {report.copied_objects} new object(s) "
            f"({format_size(report.copied_bytes)}) and create snapshot {report.snapshot}"
        )
        print("Dry run: nothing was written. Use --execute to run the backup.")
    else:
        print(
            f"Copied {report.copied_objects} new object(s) "
            f"({format_size(report.copied_bytes)})"
        )
        print(f"Snapshot created: {report.snapshot}")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    snapshots = list_snapshots(args.dest)
    if not snapshots:
        print("No snapshots found.")
        return 0
    for name in snapshots:
        print(name)
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    report = verify_snapshot(args.dest, args.snapshot)
    if report.ok:
        print(f"Snapshot {report.snapshot}: {report.checked} file(s) checked, all OK.")
        return 0
    print(f"Snapshot {report.snapshot}: PROBLEMS FOUND", file=sys.stderr)
    for path in report.missing:
        print(f"  missing:   {path}", file=sys.stderr)
    for path in report.corrupted:
        print(f"  corrupted: {path}", file=sys.stderr)
    return 1


def _cmd_restore(args: argparse.Namespace) -> int:
    report = restore_snapshot(args.dest, args.target, args.snapshot, execute=args.execute)
    size = format_size(report.total_bytes)
    if report.dry_run:
        print(f"Would restore {report.files} file(s) ({size}) from {report.snapshot}")
        print("Dry run: nothing was written. Use --execute to restore.")
    else:
        print(f"Restored {report.files} file(s) ({size}) from {report.snapshot}")
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    diff = compare_snapshots(args.dest, args.first, args.second)
    if not diff.has_changes:
        print("No differences between the snapshots.")
        return 0
    for path in diff.added:
        print(f"+ {path}")
    for path in diff.modified:
        print(f"~ {path}")
    for path in diff.deleted:
        print(f"- {path}")
    print(
        f"Added: {len(diff.added)}  Modified: {len(diff.modified)}  "
        f"Deleted: {len(diff.deleted)}"
    )
    return 0


COMMANDS = {
    "backup": _cmd_backup,
    "list": _cmd_list,
    "verify": _cmd_verify,
    "diff": _cmd_diff,
    "restore": _cmd_restore,
}


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    try:
        return COMMANDS[args.command](args)
    except (BackupError, ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
