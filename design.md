# ExcelVC Design

## 1. 背景和目标

ExcelVC 是一个基于终端的本地表格内容版本管理工具，使用 `uv + Python` 实现，命令形式为：

```bash
excelvc <command> [args]
```

目标是为当前目录下的表格文件提供类似 Git 的版本管理能力，重点不是比较 `.xlsx` 二进制文件，而是比较表格中的有效内容。

首版本 MVP 需要支持：

- `init`: 在当前目录创建版本仓库。
- `add`: 添加需要版本管理的表格文件。
- `status`: 查看当前工作区、暂存区和最新提交之间的状态。
- `commit`: 提交当前暂存变更。
- `log`: 查看提交记录。
- `reflog`: 查看引用变更记录。
- `reset`: 恢复到指定提交。
- `diff`: 展示差异。

支持文件格式：

- `.xlsx`
- `.xls`
- `.csv`

后续核心功能：

- 分支：`checkout` / `switch`
- `stash`
- 更多 Git-like 本地操作。
- 不包含远程仓库相关功能，例如 `clone`、`fetch`、`pull`、`push`。

## 2. 设计原则

### 2.1 内容优先

`.xlsx` 文件本质是 zip 包，内部 XML 顺序、样式 id、元数据、编辑器写入痕迹都可能变化。ExcelVC 不直接 diff 二进制文件，而是先把表格解析成稳定的标准快照，再基于快照做 diff。

```text
workbook file
  -> normalized snapshot
  -> content hash
  -> commit object
  -> terminal diff
```

### 2.2 Git-like, but spreadsheet-aware

命令体验尽量接近 Git，但 diff 展示必须适合表格：

- 支持按 sheet 展示。
- 支持按单元格地址展示。
- 支持 CSV 的行列展示。
- 后续支持表头和主键识别，展示业务语义 diff。

### 2.3 当前目录仓库

`excelvc init` 在当前目录创建 `.excelvc/`。仓库只管理当前目录及其子目录内显式 `add` 的文件。

### 2.4 MVP 保持简单

首版本优先保证：

- 能可靠保存版本。
- 能清楚展示变化。
- 能恢复提交。
- 数据结构后续可扩展。

样式 diff、公式计算结果、复杂 merge、分支冲突处理可以后置。

## 3. 技术选型

### 3.1 运行和打包

- Python 版本：建议 `>=3.11`。
- 包管理：`uv`。
- CLI 入口：`excelvc`。
- 项目结构使用 `pyproject.toml`。

建议依赖：

```toml
[project]
dependencies = [
  "typer>=0.12",
  "rich>=13.0",
  "openpyxl>=3.1",
  "xlrd>=2.0",
]

[project.scripts]
excelvc = "excelvc.cli:app"
```

说明：

- `typer`: 实现 CLI。
- `rich`: 实现彩色终端输出、表格、diff 高亮。
- `openpyxl`: 解析 `.xlsx`。
- `xlrd`: 解析 `.xls`。注意新版 `xlrd` 只支持 `.xls`，这是符合需求的。
- Python 标准库 `csv`: 解析 `.csv`。
- Python 标准库 `sqlite3`: 可选。MVP 可以先用 JSON 文件，后续如需查询优化再引入 SQLite。

## 4. 仓库目录设计

`excelvc init` 创建：

```text
.excelvc/
  HEAD
  config.json
  index.json
  refs/
    heads/
      main
  logs/
    HEAD
    refs/
      heads/
        main
  objects/
    commits/
    trees/
    snapshots/
    files/
  stash/
```

### 4.1 HEAD

MVP 中默认分支为 `main`。

`.excelvc/HEAD` 内容：

```text
ref: refs/heads/main
```

分离 HEAD 可后续支持。

### 4.2 refs

`.excelvc/refs/heads/main` 保存当前分支最新 commit id。

如果还没有提交，文件可以不存在或为空。

### 4.3 index.json

暂存区，记录已经 `add` 的文件和对应快照。

示例：

```json
{
  "version": 1,
  "entries": {
    "报价表.xlsx": {
      "path": "报价表.xlsx",
      "file_hash": "sha256:...",
      "snapshot_id": "sha256:...",
      "parser": "xlsx",
      "added_at": "2026-06-22T10:20:30+08:00"
    }
  }
}
```

### 4.4 objects

对象全部使用内容寻址，id 建议为：

```text
sha256:<hex>
```

MVP 可以用文件名保存时去掉 `sha256:` 前缀。

```text
.excelvc/objects/
  commits/<hash>.json
  trees/<hash>.json
  snapshots/<hash>.json
  files/<hash>
```

`files/` 保存原始文件内容，用于 reset 恢复。

`snapshots/` 保存解析后的标准快照，用于 diff。

`trees/` 保存一次提交中每个路径对应的 file object 和 snapshot object。

`commits/` 保存提交元数据和 tree 指针。

## 5. 对象模型

### 5.1 Commit Object

```json
{
  "type": "commit",
  "version": 1,
  "tree": "sha256:tree_hash",
  "parents": ["sha256:parent_commit_hash"],
  "author": {
    "name": "local",
    "email": null
  },
  "message": "更新报价表",
  "created_at": "2026-06-22T10:20:30+08:00"
}
```

MVP 只支持单 parent。merge commit 后续支持。

### 5.2 Tree Object

```json
{
  "type": "tree",
  "version": 1,
  "entries": {
    "报价表.xlsx": {
      "path": "报价表.xlsx",
      "file_hash": "sha256:...",
      "snapshot_id": "sha256:...",
      "mode": "file",
      "format": "xlsx"
    },
    "data/items.csv": {
      "path": "data/items.csv",
      "file_hash": "sha256:...",
      "snapshot_id": "sha256:...",
      "mode": "file",
      "format": "csv"
    }
  }
}
```

### 5.3 Snapshot Object

快照是 ExcelVC 的核心。它必须是稳定、可排序、可 hash 的标准 JSON。

#### xlsx/xls snapshot

```json
{
  "type": "workbook_snapshot",
  "version": 1,
  "format": "xlsx",
  "sheets": [
    {
      "name": "报价表",
      "index": 0,
      "max_row": 20,
      "max_column": 5,
      "cells": [
        {
          "address": "A1",
          "row": 1,
          "column": 1,
          "value": "物料编码",
          "formula": null,
          "data_type": "str"
        },
        {
          "address": "C2",
          "row": 2,
          "column": 3,
          "value": 12.5,
          "formula": "=A2*B2",
          "data_type": "number"
        }
      ],
      "merged_cells": [
        "A1:C1"
      ]
    }
  ]
}
```

MVP 字段：

- `sheet.name`
- `sheet.index`
- `cell.address`
- `cell.row`
- `cell.column`
- `cell.value`
- `cell.formula`
- `cell.data_type`
- `merged_cells`

暂不纳入 MVP diff 的字段：

- 样式。
- 批注。
- 冻结窗格。
- 列宽行高。
- 图表。
- 图片。
- 数据验证。
- 公式计算结果。

这些可以在 snapshot 中预留，但默认不参与 hash 或 diff，避免噪音过大。

#### csv snapshot

```json
{
  "type": "csv_snapshot",
  "version": 1,
  "format": "csv",
  "dialect": {
    "delimiter": ",",
    "quotechar": "\"",
    "encoding": "utf-8-sig"
  },
  "rows": [
    ["物料编码", "名称", "单价"],
    ["M001", "铜线", "12.5"]
  ]
}
```

CSV 首版本建议：

- 默认尝试 `utf-8-sig`。
- 失败时尝试 `utf-8`。
- 再失败时尝试系统常见中文编码，如 `gb18030`。
- 解析成功后统一存为 Unicode 字符串。

## 6. 快照规范化规则

为了让 hash 稳定，必须做规范化。

### 6.1 JSON 序列化

所有 object 写入前使用：

- `sort_keys=True`
- 紧凑分隔符。
- UTF-8。
- 时间字段使用 ISO 8601。

内容 hash 基于规范化后的 bytes 计算。

### 6.2 空单元格处理

Excel 中大量空单元格不应进入 snapshot。

MVP 规则：

- 只记录非空值或非空公式的单元格。
- 空字符串是否记录需要谨慎。建议将 `""` 视作有值，因为用户可能明确输入了空字符串公式结果或文本。

### 6.3 数字和日期

MVP 规则：

- 数字保留 Python 解析后的数值。
- 日期转为 ISO 8601 字符串，并记录 `data_type = "date"`。
- 不在 MVP 中处理 Excel 显示格式差异。

后续可以加入显示值字段：

```json
{
  "value": 45123,
  "display_value": "2023-07-16",
  "data_type": "date"
}
```

### 6.4 公式

Excel 公式需要和单元格值分开。

MVP：

- `.xlsx` 使用 `openpyxl.load_workbook(data_only=False)` 读取公式文本。
- 如果 cell 是公式，`formula` 保存公式文本。
- `value` 对公式单元格可以保存公式文本或置空。建议：
  - `formula`: `=SUM(A1:A3)`
  - `value`: null

后续可以读取缓存计算值，但不同工具保存行为不稳定，不能作为 MVP 的可靠基础。

## 7. CLI 命令设计

### 7.1 init

```bash
excelvc init
```

行为：

- 如果当前目录没有 `.excelvc/`，创建仓库。
- 初始化默认分支 `main`。
- 创建空 `index.json`。
- 如果已经存在 `.excelvc/`，提示已经初始化。

输出示例：

```text
Initialized empty ExcelVC repository in /path/to/project/.excelvc
```

### 7.2 add

```bash
excelvc add <path>...
excelvc add .
```

行为：

- 只接受 `.xlsx`、`.xls`、`.csv`。
- 如果传入目录，递归扫描支持格式。
- 解析文件，生成 snapshot。
- 保存原始 file object。
- 保存 snapshot object。
- 更新 `index.json`。

不支持的文件忽略并提示。

输出示例：

```text
added: 报价表.xlsx
added: data/items.csv
```

### 7.3 status

```bash
excelvc status
```

比较三组状态：

- HEAD commit tree。
- index。
- working tree。

需要展示：

```text
On branch main

Changes to be committed:
  modified: 报价表.xlsx
  new file: data/items.csv

Changes not staged for commit:
  modified: 成本表.xlsx
  deleted: old.csv

Untracked files:
  临时表.xlsx
```

MVP 状态分类：

- `untracked`: 工作区存在，但 HEAD 和 index 都没有。
- `staged new file`: index 有，HEAD 没有。
- `staged modified`: index 与 HEAD 不同。
- `staged deleted`: index 标记删除，HEAD 有。
- `modified`: 工作区与 index 不同。
- `deleted`: index 有，工作区没有。

### 7.4 commit

```bash
excelvc commit -m "更新报价表"
```

行为：

- 使用 index 生成 tree object。
- parent 为当前 HEAD 指向的 commit。
- 生成 commit object。
- 更新当前分支 ref。
- 写入 reflog。

如果没有 staged changes：

```text
nothing to commit
```

输出示例：

```text
[main abc1234] 更新报价表
 2 files changed
```

### 7.5 log

```bash
excelvc log
excelvc log --oneline
```

默认输出：

```text
commit sha256:abc...
Author: local
Date:   2026-06-22 10:20:30 +0800

    更新报价表
```

`--oneline` 输出：

```text
abc1234 更新报价表
def5678 初始提交
```

### 7.6 reflog

```bash
excelvc reflog
```

展示 HEAD 或分支 ref 的历史移动：

```text
abc1234 HEAD@{0}: commit: 更新报价表
def5678 HEAD@{1}: commit: 初始提交
```

reflog 文件可以使用 line-delimited JSON：

```json
{"old":"sha256:def...","new":"sha256:abc...","action":"commit","message":"更新报价表","created_at":"2026-06-22T10:20:30+08:00"}
```

### 7.7 diff

```bash
excelvc diff
excelvc diff --cached
excelvc diff HEAD~1 HEAD
excelvc diff <commit-a> <commit-b>
excelvc diff --sheet 报价表
excelvc diff -- file.xlsx
```

默认行为：

- `excelvc diff`: 比较 index 和 working tree。
- `excelvc diff --cached`: 比较 HEAD 和 index。
- `excelvc diff A B`: 比较两个 commit。

MVP 支持：

- 文件新增、删除、修改。
- workbook sheet 新增、删除。
- cell 值变化。
- cell 公式变化。
- CSV 行列变化。

#### terminal diff 输出示例

文件级：

```diff
diff --excelvc a/报价表.xlsx b/报价表.xlsx
```

sheet 级：

```diff
[Sheet: 报价表]
- C2    10
+ C2    12

- D8    formula: =SUM(D2:D7)
+ D8    formula: =SUM(D2:D6)
```

CSV：

```diff
[CSV: data/items.csv]
- row 2 col 3    10
+ row 2 col 3    12
```

新增 sheet：

```diff
+ Sheet: 新报价表
+ A1    物料编码
+ B1    名称
+ C1    单价
```

删除 sheet：

```diff
- Sheet: 旧报价表
- A1    物料编码
- B1    名称
```

### 7.8 reset

MVP 只实现安全且明确的模式：

```bash
excelvc reset --hard <commit>
```

行为：

- 将 HEAD 当前分支移动到 `<commit>`。
- 将 index 恢复成该 commit 的 tree。
- 将工作区中被管理的文件恢复为该 commit 中保存的原始文件内容。
- 如果工作区有未提交修改，执行前提示风险。

为了适合脚本化，可以提供：

```bash
excelvc reset --hard <commit> --yes
```

后续支持：

```bash
excelvc reset --soft <commit>
excelvc reset --mixed <commit>
```

### 7.9 checkout / switch

后续功能。

建议设计：

```bash
excelvc switch <branch>
excelvc switch -c <branch>
excelvc checkout <commit>
excelvc checkout -- <path>
```

语义：

- `switch`: 分支切换。
- `checkout <commit>`: 分离 HEAD 查看历史。
- `checkout -- <path>`: 从 HEAD 恢复单个文件。

### 7.10 stash

后续功能。

建议设计：

```bash
excelvc stash
excelvc stash list
excelvc stash pop
excelvc stash apply stash@{0}
```

stash object 可以保存：

- base commit。
- working tree snapshot。
- index snapshot。
- message。

## 8. Diff 算法设计

### 8.1 文件级 diff

比较两个 tree：

```text
old tree entries
new tree entries
```

结果：

- added file
- deleted file
- modified file
- unchanged file

文件是否修改基于 `snapshot_id`。原始文件 hash 变化但 snapshot 不变时，默认不认为内容变化。

后续可以提供：

```bash
excelvc status --binary
```

用于显示二进制文件本身变化但内容快照不变的情况。

### 8.2 Workbook diff

对 `.xlsx` / `.xls`：

1. 按 sheet name 建立映射。
2. 对比 sheet 新增、删除。
3. 同名 sheet 内对比 cell。
4. 对比 merged cells。

MVP 不处理 sheet rename 检测。sheet 改名会显示为删除旧 sheet、新增新 sheet。

### 8.3 Cell diff

对同一个 sheet：

```text
old cells by address
new cells by address
```

比较字段：

- `value`
- `formula`
- `data_type`

变化类型：

- cell added
- cell deleted
- cell modified
- formula modified

终端展示时，一次变化尽量展示成一组：

```diff
~ C2
- value: 10
+ value: 12
```

如果公式变了：

```diff
~ D8
- formula: =SUM(D2:D7)
+ formula: =SUM(D2:D6)
```

### 8.4 CSV diff

MVP 可以使用坐标 diff：

```text
row index + column index
```

算法：

1. 用 csv parser 读取 rows。
2. 逐行逐列比较。
3. 行数不同，展示新增行或删除行。

但是直接按行号比较会在插入行时产生大量噪音。后续应加入表格语义 diff：

- 第一行作为 header。
- 自动识别主键列。
- 或允许配置主键列。

### 8.5 表格语义 diff

后续增强功能，但数据结构需要提前考虑。

配置示例：

```json
{
  "table_keys": {
    "报价表.xlsx": {
      "报价表": ["物料编码"]
    },
    "data/items.csv": {
      "__csv__": ["物料编码"]
    }
  }
}
```

展示示例：

```diff
[报价表] key=物料编码

~ M001
- 单价: 10
+ 单价: 12

+ M003
+ 名称: 胶带
+ 单价: 2.5

- M002
- 名称: 铁芯
- 单价: 8
```

这个模式适合 BOM、报价单、库存表、采购表。

## 9. 配置文件

`.excelvc/config.json`：

```json
{
  "version": 1,
  "default_branch": "main",
  "user": {
    "name": "local",
    "email": null
  },
  "diff": {
    "show_formulas": true,
    "show_merged_cells": true,
    "show_styles": false
  },
  "csv": {
    "encodings": ["utf-8-sig", "utf-8", "gb18030"]
  },
  "ignore": [
    "~$*.xlsx"
  ]
}
```

后续可支持 `.excelvcignore`，语义接近 `.gitignore`。

## 10. 错误处理和边界情况

### 10.1 Excel 临时文件

Excel 打开文件时可能生成：

```text
~$报价表.xlsx
```

默认忽略。

### 10.2 解析失败

如果文件损坏或格式不支持：

```text
error: failed to parse 报价表.xlsx: <reason>
```

`add` 应该失败并不更新该文件的 index entry。

### 10.3 大文件

MVP 可接受一次性解析。后续优化：

- streaming read。
- sheet 懒加载。
- snapshot 压缩。
- diff 分页输出。

### 10.4 reset 覆盖用户文件

`reset --hard` 会覆盖工作区文件，必须有保护：

- 如果存在未提交修改，要求确认。
- `--yes` 用于跳过确认。
- 可以先把被覆盖文件写入 `.excelvc/backups/`，作为后续增强。

### 10.5 删除文件

Git 中 `git add deleted_file` 会暂存删除。ExcelVC 可设计：

```bash
excelvc add deleted_file.xlsx
```

如果文件在 HEAD 或 index 中存在，但工作区不存在，则 index 标记为 deleted。

index 示例：

```json
{
  "path": "old.xlsx",
  "deleted": true
}
```

## 11. 推荐代码结构

```text
excelvc/
  __init__.py
  cli.py
  repo.py
  config.py
  index.py
  objects.py
  refs.py
  status.py
  commit.py
  reset.py
  diff/
    __init__.py
    model.py
    engine.py
    render_terminal.py
  parsers/
    __init__.py
    base.py
    xlsx.py
    xls.py
    csv.py
  snapshots/
    __init__.py
    normalize.py
    hash.py
  utils/
    paths.py
    time.py
    jsonio.py
tests/
  test_init.py
  test_add_commit.py
  test_status.py
  test_diff_xlsx.py
  test_diff_csv.py
  test_reset.py
```

### 11.1 关键模块职责

`repo.py`：

- 查找 `.excelvc/`。
- 初始化仓库。
- 读取 HEAD、refs、config、index。

`objects.py`：

- 写入和读取 commit/tree/snapshot/file object。
- 计算 hash。

`parsers/`：

- 将不同文件格式解析成统一 snapshot。

`diff/engine.py`：

- 输入 old snapshot 和 new snapshot。
- 输出结构化 diff model。

`diff/render_terminal.py`：

- 将 diff model 渲染为终端文本和彩色输出。

`status.py`：

- 比较 HEAD、index、working tree。

`reset.py`：

- 根据 commit tree 恢复 index 和工作区文件。

## 12. MVP 开发顺序

建议按以下顺序实现：

1. 项目脚手架：`pyproject.toml`、CLI 入口、测试框架。
2. `init`：创建 `.excelvc/`。
3. snapshot parser：先实现 `.csv`，再实现 `.xlsx`，最后 `.xls`。
4. object store：保存 file、snapshot、tree、commit。
5. `add`：生成 snapshot 并更新 index。
6. `commit`：从 index 创建 commit。
7. `log` / `reflog`。
8. `status`。
9. `diff`：先文件级，再 CSV，再 xlsx/xls cell diff。
10. `reset --hard`。

这个顺序可以让每一步都有可运行的 CLI 验证。

## 13. MVP 验收标准

### 13.1 初始化和提交

```bash
excelvc init
excelvc add .
excelvc commit -m "initial commit"
excelvc log --oneline
```

预期：

- `.excelvc/` 创建成功。
- 支持格式文件进入 index。
- commit 成功生成。
- log 能看到提交。

### 13.2 状态识别

修改一个 `.xlsx` 或 `.csv` 后：

```bash
excelvc status
```

预期：

- 文件出现在 `Changes not staged for commit`。

执行：

```bash
excelvc add changed.xlsx
excelvc status
```

预期：

- 文件移动到 `Changes to be committed`。

### 13.3 diff 展示

修改单元格后：

```bash
excelvc diff
```

预期：

- 显示 sheet 名。
- 显示单元格地址。
- 显示旧值和新值。

### 13.4 reset 恢复

```bash
excelvc reset --hard HEAD~1 --yes
```

预期：

- 当前分支 ref 回到指定提交。
- index 与该提交一致。
- 工作区被管理文件恢复为该提交版本。

## 14. Git-like 本地能力补齐

ExcelVC 的目标不是完整复制 Git 的底层对象库、网络协议和文本补丁生态，而是对齐 Git 对本地版本管理最常用的 porcelain 操作，并让这些操作基于表格内容快照工作。

### 14.1 范围划分

明确不实现的 Git 能力：

- 远程和联网：`clone`、`fetch`、`pull`、`push`、`remote`、`ls-remote`。
- 邮件和补丁流：`am`、`format-patch`、`send-email`、`request-pull`。
- GUI 和 Web：`gitk`、`gui`、`citool`、`gitweb`、`instaweb`。
- 外部 VCS 互操作：`svn`、`p4`、`cvsimport`、`cvsexportcommit`、`archimport`。
- 多工作树和子模块：`worktree`、`submodule`。
- 底层 plumbing 和仓库维护细节：`hash-object`、`cat-file`、`commit-tree`、`read-tree`、`update-index`、`pack-*`、`gc`、`fsck`、`repack`、`prune` 等。
- 签名和凭据：`verify-commit`、`verify-tag`、`credential-*`。

ExcelVC 需要实现的本地 porcelain 能力：

| Git 能力 | ExcelVC 命令 | 说明 |
| --- | --- | --- |
| 仓库初始化 | `init` | 已在 MVP 实现 |
| 暂存 | `add`、`rm`、`mv` | 管理表格文件的增删改和重命名 |
| 查看状态 | `status`、`ls-files` | 展示工作区、index、HEAD 和已跟踪文件 |
| 提交历史 | `commit`、`log`、`show`、`reflog` | 查看提交、提交详情和引用移动 |
| 差异 | `diff` | 工作区、暂存区、提交之间的表格内容 diff |
| 恢复和重置 | `restore`、`checkout -- <path>`、`reset --soft/--mixed/--hard` | 恢复文件或移动 HEAD/index |
| 分支 | `branch`、`switch`、`checkout <branch>` | 创建、删除、列出、切换分支 |
| 分离 HEAD | `checkout <commit>` | 查看历史提交，不移动分支引用 |
| 标签 | `tag`、`show <tag>` | 给提交命名 |
| 临时保存 | `stash`、`stash list`、`stash pop`、`stash apply`、`stash drop` | 保存 index 和工作区改动 |
| 历史操作 | `cherry-pick`、`revert` | 把已有提交变更应用到当前分支，或生成反向提交 |
| 分支整合 | `merge`、`rebase` | 首版支持安全场景，复杂冲突留给后续增强 |
| 清理 | `clean` | 删除未跟踪的表格文件，默认 dry-run |
| 配置 | `config` | 读取和设置 `.excelvc/config.json` |
| 忽略 | `.excelvcignore` | 忽略临时表格和用户配置的模式 |
| 搜索 | `grep` | 在 snapshot 值和公式中搜索 |
| 归档 | `archive` | 从提交导出被管理文件 |

### 14.2 本轮非 MVP 实现目标

本轮在 MVP 之上补齐以下能力：

```bash
excelvc config --list
excelvc config get <key>
excelvc config set <key> <value>

excelvc branch
excelvc branch <name>
excelvc branch -d <name>
excelvc switch <branch>
excelvc switch -c <branch>
excelvc checkout <branch-or-commit>
excelvc checkout -- <path>...

excelvc restore <path>...
excelvc restore --staged <path>...
excelvc rm <path>...
excelvc mv <source> <target>
excelvc ls-files

excelvc tag
excelvc tag <name> [commit]
excelvc tag -d <name>
excelvc show <commit-or-tag>

excelvc stash
excelvc stash list
excelvc stash apply [stash@{n}]
excelvc stash pop [stash@{n}]
excelvc stash drop [stash@{n}]

excelvc cherry-pick <commit>
excelvc revert <commit>
excelvc merge <branch-or-commit>
excelvc rebase <branch-or-commit>

excelvc clean -n
excelvc clean -f
excelvc grep <pattern>
excelvc archive <commit> --output <zip>
```

实现约束：

- `switch`、`checkout`、`merge`、`rebase`、`reset --hard` 在覆盖工作区前必须检查未提交变更，除非用户传入 `--force` 或 `--yes`。
- `merge` 首版支持 fast-forward 和无冲突三方合并；有同一路径双方都修改时中止，并写入清晰错误。
- `rebase` 首版按当前分支相对目标分支的线性提交逐个 cherry-pick；遇到冲突中止。
- `cherry-pick` 和 `revert` 首版基于 tree-level 三方比较，不尝试单元格级自动冲突合并。
- `stash` 保存 base commit、index tree、working tree、原始文件对象，并在 `pop` 成功后删除 stash。
- `archive` 只导出指定 commit 中被管理的原始文件，不导出 `.excelvc/`。

### 14.3 后续增强

以下能力保留为增强项，不阻塞本轮 Git-like 本地能力：

- `bisect`：需要用户提供测试命令，并自动 checkout 历史提交。
- `blame`：表格单元格级 blame 需要记录每个 cell 最后修改提交。
- `describe`：基于 tag 生成可读版本名。
- `shortlog`：按作者聚合提交。
- `range-diff`：比较两段提交序列。
- `notes`：给提交或路径附加说明。
- `ignore` 调试：类似 `check-ignore` 的解释输出。
- `merge --continue/--abort`、`rebase --continue/--abort`：需要更完整的冲突状态机。

### 14.4 语义 diff

加入表头识别和主键配置：

```bash
excelvc diff --mode table
excelvc config table-key 报价表.xlsx 报价表 物料编码
```

### 14.5 样式和批注 diff

可选：

```bash
excelvc diff --styles
excelvc diff --comments
```

默认不展示，避免噪音。

### 14.6 merge

后续可实现：

```bash
excelvc merge <branch>
```

表格 merge 比普通文本复杂，建议基于 snapshot 做三方合并：

```text
base snapshot
ours snapshot
theirs snapshot
```

冲突输出可以写入：

```text
.excelvc/MERGE_HEAD
.excelvc/conflicts/
```

MVP 不实现 merge。

## 15. 关键决策总结

- 使用 `.excelvc/` 保存本地仓库。
- 使用内容寻址对象模型，接近 Git。
- 保存原始文件对象用于 reset 恢复。
- 保存标准化 snapshot 用于 status 和 diff。
- MVP diff 以坐标 diff 为主。
- 语义 diff、样式 diff、merge、stash、分支放到后续阶段逐步增强。
- `.xlsx` / `.xls` / `.csv` 全部转换成统一快照模型后再比较。
