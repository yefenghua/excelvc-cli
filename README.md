# ExcelVC

ExcelVC is a local, Git-like version control tool for spreadsheet content.
It tracks stable spreadsheet snapshots instead of binary workbook noise, so
changes in `.xlsx`, `.xls`, and `.csv` files are shown as meaningful cell,
row, sheet, and table diffs.

The CLI entry point is:

```bash
excelvc <command> [args]
```

## Why

Spreadsheet files often change at the binary level even when the useful table
content did not. ExcelVC parses each supported file into a normalized JSON
snapshot, hashes that snapshot, stores the original file for restore/reset, and
renders terminal-friendly diffs.

```text
workbook file
  -> normalized snapshot
  -> content hash
  -> commit object
  -> terminal diff
```

## Supported Formats

- `.xlsx`
- `.xls`
- `.csv`

## Requirements

- Python 3.11+
- uv

Install uv:

macOS:

```bash
brew install uv
```

Windows PowerShell:

```powershell
winget install astral-sh.uv
```

## Quick Start

Run from the project checkout without installing globally:

macOS:

```bash
cd "/path/to/excelvc-cli"
uv run excelvc --help
```

Windows PowerShell:

```powershell
cd "C:\path\to\excelvc-cli"
uv run excelvc --help
```

Try it in a sample directory:

macOS:

```bash
mkdir /tmp/excelvc-demo
cd /tmp/excelvc-demo
printf "sku,name,price\nM001,Copper,10\n" > items.csv

uv run --project "/path/to/excelvc-cli" excelvc init
uv run --project "/path/to/excelvc-cli" excelvc add .
uv run --project "/path/to/excelvc-cli" excelvc commit -m "initial import"

printf "sku,name,price\nM001,Copper,12\n" > items.csv
uv run --project "/path/to/excelvc-cli" excelvc status
uv run --project "/path/to/excelvc-cli" excelvc diff
```

Windows PowerShell:

```powershell
mkdir $env:TEMP\excelvc-demo
cd $env:TEMP\excelvc-demo
"sku,name,price`nM001,Copper,10" | Set-Content items.csv -Encoding utf8

uv run --project "C:\path\to\excelvc-cli" excelvc init
uv run --project "C:\path\to\excelvc-cli" excelvc add .
uv run --project "C:\path\to\excelvc-cli" excelvc commit -m "initial import"

"sku,name,price`nM001,Copper,12" | Set-Content items.csv -Encoding utf8
uv run --project "C:\path\to\excelvc-cli" excelvc status
uv run --project "C:\path\to\excelvc-cli" excelvc diff
```

## Install As A CLI

Install from the local checkout as an editable uv tool:

```bash
uv tool install --editable .
excelvc --help
```

If your shell cannot find `excelvc`, make sure uv's tool bin directory is on
your `PATH`.

## Command Overview

Repository and staging:

```bash
excelvc init
excelvc add <path>...
excelvc add .
excelvc rm <path>...
excelvc mv <source> <target>
excelvc status
excelvc ls-files
```

History:

```bash
excelvc commit -m "message"
excelvc log
excelvc log --oneline
excelvc show [commit-or-tag]
excelvc reflog
```

Diff:

```bash
excelvc diff
excelvc diff --cached
excelvc diff HEAD~1 HEAD
excelvc diff --sheet Sheet1
excelvc diff --mode table
```

Restore and reset:

```bash
excelvc restore <path>...
excelvc restore --staged <path>...
excelvc checkout -- <path>...
excelvc reset --soft <commit>
excelvc reset --mixed <commit>
excelvc reset --hard <commit> --yes
```

Branches, tags, and history operations:

```bash
excelvc branch
excelvc branch <name>
excelvc branch -d <name>
excelvc switch <branch>
excelvc switch -c <branch>
excelvc checkout <branch-or-commit>

excelvc tag
excelvc tag <name> [commit]
excelvc tag -d <name>

excelvc stash
excelvc stash list
excelvc stash apply [stash@{n}]
excelvc stash pop [stash@{n}]
excelvc stash drop [stash@{n}]

excelvc cherry-pick <commit>
excelvc revert <commit>
excelvc merge <branch-or-commit>
excelvc rebase <branch-or-commit>
```

Other local commands:

```bash
excelvc config --list
excelvc config get <key>
excelvc config set <key> <value>
excelvc config table-key <file> <sheet-or-__csv__> <column> [column...]

excelvc clean -n
excelvc clean -f
excelvc grep <pattern>
excelvc archive <commit> --output snapshot.zip
```

## Semantic Table Diff

Coordinate diffs are useful for raw spreadsheets, but business tables are often
easier to review by key. Configure a table key and use table diff mode:

```bash
excelvc config table-key items.csv __csv__ sku
excelvc diff --mode table
```

Example output:

```diff
[CSV: items.csv key=sku]
~ M001
- price: 10
+ price: 12
+ M003
+ sku: M003
+ name: Tape
+ price: 2
```

For workbook files, use the sheet name instead of `__csv__`:

```bash
excelvc config table-key quote.xlsx QuoteSheet SKU
excelvc diff --mode table --sheet QuoteSheet
```

## Ignore Rules

ExcelVC ignores Excel temporary files such as `~$*.xlsx` by default.

Add `.excelvcignore` in the repository root to ignore additional supported
spreadsheet files:

```text
scratch-*.csv
exports/*.xlsx
```

The `ignore` list in `.excelvc/config.json` is also honored.

## Repository Layout

`excelvc init` creates a local `.excelvc/` directory:

```text
.excelvc/
  HEAD
  config.json
  index.json
  refs/
  logs/
  objects/
  stash/
```

Objects are content-addressed with SHA-256:

- `objects/files/` stores original file bytes for reset and checkout.
- `objects/snapshots/` stores normalized spreadsheet snapshots.
- `objects/trees/` stores path-to-object mappings.
- `objects/commits/` stores commit metadata and parent links.

## Development

Install dependencies and run tests through uv:

```bash
uv run python -m unittest discover -v
```

Run the CLI from the checkout:

```bash
uv run excelvc --help
```

## Scope

ExcelVC intentionally focuses on local spreadsheet version control. It does not
implement remote/network operations such as `clone`, `fetch`, `pull`, `push`,
or `remote`.

See `design.md` for the full design notes and command semantics.

