# Incremental Backup

[Português (resumo)](README.pt-BR.md)

![Tests](https://github.com/felipedev-ti/backup-incremental/actions/workflows/tests.yml/badge.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Release](https://img.shields.io/github/v/release/felipedev-ti/backup-incremental)

Command-line incremental backup tool written in **pure Python**, using only the standard library. No dependencies, no `pip install`.

Each run copies only content that is new, keeps every previous version as a snapshot, and can verify and restore backups. A backup only exists once you have tested the restore, so verifying and restoring are first-class commands.

## Why it is safe

- **Dry run by default.** Without `--execute`, `backup` and `restore` only show what they would do and write nothing.
- **Old versions are never overwritten.** Every run that finds changes creates a new snapshot; existing snapshots and stored contents are left untouched.
- **Every copy is verified.** Each file is checked against its SHA-256 before it enters the backup. If a file changes while it is being copied, the run aborts and no snapshot is written.
- **Snapshots are written last.** A snapshot is only saved after all its data has been copied and verified, so it never points to missing data.
- **Restore never overwrites.** If any target file already exists, nothing is restored. Every restored file is verified before being put in place.
- **Unsafe manifests are rejected.** Paths such as `../x` or absolute paths inside a snapshot are refused on restore.
- **The destination cannot be inside the source**, which would make the backup copy itself.
- **Atomic writes.** Files are written under a temporary name and renamed, so an interrupted run never leaves a half-written file behind.

## Requirements

- Python 3.10 or newer
- Nothing else

## Installation

```bash
git clone https://github.com/felipedev-ti/backup-incremental.git
cd backup-incremental
export PYTHONPATH=src
python -m incbackup --version
```

## Usage

```text
incbackup backup  SOURCE DEST [--execute]
incbackup list    DEST
incbackup verify  DEST [--snapshot NAME]
incbackup restore DEST TARGET [--snapshot NAME] [--execute]
```

### Back up a folder

First, a dry run:

```bash
python -m incbackup backup ~/Documents /mnt/backup
```

```text
Added: 2  Modified: 0  Deleted: 0  Unchanged: 0
Would copy 2 new object(s) (10 B) and create snapshot 20261203T002955Z.json
Dry run: nothing was written. Use --execute to run the backup.
```

Then for real:

```bash
python -m incbackup backup ~/Documents /mnt/backup --execute
```

```text
Added: 2  Modified: 0  Deleted: 0  Unchanged: 0
Copied 2 new object(s) (10 B)
Snapshot created: 20261203T002955Z.json
```

Running it again with nothing changed creates no new snapshot:

```text
Nothing changed since the last snapshot. No new snapshot created.
```

### List and verify

```bash
python -m incbackup list /mnt/backup
python -m incbackup verify /mnt/backup
```

```text
Snapshot 20261203T002955Z.json: 2 file(s) checked, all OK.
```

If something is wrong, `verify` lists the missing or corrupted files and exits with code 1.

### Restore

Restore into an empty or new folder. Dry run first, then `--execute`:

```bash
python -m incbackup restore /mnt/backup ~/restored
python -m incbackup restore /mnt/backup ~/restored --execute
```

By default the newest snapshot is used. Pick another one with `--snapshot 20261203T002955Z`. Restored files keep their original modification time.

## How it works

The backup destination is organized by content, not by copy:

```text
dest/
  objects/ab/ab3f...                  file contents, named by their SHA-256
  snapshots/20261203T002955Z.json     one manifest per backup run
```

- A **snapshot** is a JSON manifest listing every file with its relative path, size, modification time and SHA-256.
- A file's content is copied only if its hash is not already in `objects/`. Modified files copy only the new content, identical files are stored once, and renaming a file copies nothing.
- Changes are detected by comparing content hashes between the new manifest and the latest snapshot: added, modified, deleted and unchanged.
- `verify` recomputes the hash of every stored object a snapshot needs.

## Project structure

```text
src/incbackup/
  scanner.py    directory scan and SHA-256 hashing
  manifest.py   build, save and load JSON manifests
  backup.py     diff between manifests and incremental copy
  verify.py     snapshot lookup and integrity check
  restore.py    safe restore
  cli.py        argparse command line
tests/          unit tests (unittest)
```

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

The CI runs the suite on Python 3.10, 3.11 and 3.12.

## Limitations

- Every run scans and hashes the whole source folder.
- Symbolic links and non-regular files are ignored.
- Only the modification time is preserved on restore (no permissions or ownership).
- Snapshots and stored contents are never deleted automatically.

## Roadmap

- Reuse the previous hash when size and modification time did not change
- Exclude patterns
- Pruning of old snapshots
- Compression of stored objects

## License

MIT. See [LICENSE](LICENSE).
