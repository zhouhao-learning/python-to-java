#!/usr/bin/env python3
"""为 Python 基线生成模块依赖图。只读分析：只解析源码，不执行任何项目代码。

用法：
  python depmap.py --root <仓库根目录> [--source-dir app] [--entry app/main.py] \
      [--exclude 路径=原因 ...] [--partial 路径=原因 ...] [--out-dir migration] \
      [--baseline 提交号] [--no-git]

输出：<out-dir>/depmap.json 与 <out-dir>/dependency-map.md。
层级含义：只看模块导入期的依赖，0 表示不依赖本项目其他模块，数字越大越靠上层；
“环”表示模块导入期互相依赖（Python 靠函数内延迟导入化解）。
每个文件还记录 imports_external（标准库与第三方库的顶层包名），供依赖映射调研用。
"""
from __future__ import annotations

import argparse
import ast
import json
import subprocess
from collections import defaultdict
from pathlib import Path


def parse_pairs(items: list[str] | None) -> dict[str, str]:
    """`路径=原因` 或只给路径（原因写“未说明”）。"""
    pairs: dict[str, str] = {}
    for item in items or []:
        path, sep, reason = item.partition("=")
        pairs[path.strip()] = reason.strip() if sep else "未说明"
    return pairs


def build(root: Path, source_dir: str, entry: str, excluded: dict[str, str], partial: dict[str, str],
          no_git: bool = False) -> dict:
    """返回依赖图文档：files 列表（含层级、环、可达、内部与外部导入）以及统计数字。"""
    root = Path(root).resolve()
    source_dir = source_dir.strip("/")

    def module_of(path: Path) -> str:
        parts = list(path.relative_to(root).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts = parts[:-1]
        return ".".join(parts)

    def scope_of(node: ast.AST) -> str:
        """import 语句所属范围：module（导入期执行）或 deferred（函数内执行时才导入）。"""
        return "deferred" if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) else "module"

    def collect(tree: ast.Module):
        """返回 [(范围, 行号, 模块名, 相对层级, 是否 from-import, 导入名列表)]。"""
        found = []

        def visit(node: ast.AST, scope: str) -> None:
            for child in ast.iter_child_nodes(node):
                child_scope = scope_of(child)
                if isinstance(child, ast.Import):
                    for alias in child.names:
                        found.append((scope, child.lineno, alias.name, 0, False, []))
                elif isinstance(child, ast.ImportFrom):
                    names = [alias.name for alias in child.names]
                    found.append((scope, child.lineno, child.module or "", child.level, True, names))
                visit(child, child_scope)

        visit(tree, "module")
        return found

    def tracked_files() -> list[Path]:
        """默认只看入库的文件（基线以提交为准）；--no-git 时扫描目录。"""
        if no_git:
            return sorted(p for p in (root / source_dir).rglob("*.py") if ".venv" not in p.parts)
        listed = subprocess.run(["git", "ls-files", source_dir], cwd=root, check=True,
                                capture_output=True, text=True).stdout.splitlines()
        return sorted(root / name for name in listed if name.endswith(".py"))

    files = tracked_files()
    modules = {module_of(p): p for p in files}
    packages = {m for m, p in modules.items() if p.name == "__init__.py"}
    source_pkg = (root / source_dir).name

    def resolve(base: str, level: int, me: str, is_package: bool) -> str | None:
        """import 语句的目标 → 本仓库里的模块名；外部库返回 None。

        兼容三种写法：`from app.x import y`（源码目录是包）、`from pkg.x import y`（源码目录本身在
        sys.path 上）、`from .x import y`（相对导入，按 level 从当前所在的包往上退）。
        """
        if level:
            here = me.split(".") if is_package else me.split(".")[:-1]
            here = here[: len(here) - (level - 1)] if level > 1 else here
            base = ".".join(here + ([base] if base else []))
        for candidate in (base, f"{source_pkg}.{base}" if base else base):
            if candidate in modules or candidate in packages:
                return candidate
            parts = candidate.split(".")
            if any(".".join(parts[:size]) in packages for size in range(1, len(parts) + 1)):
                return candidate
        return None

    def targets(base: str, names: list[str], from_import: bool, ancestors: set[str]) -> list[str]:
        """一条 import 语句实际牵涉的内部模块：途经的非上级包 __init__、目标模块、被导入的子模块。

        上级包的 __init__ 总是先于子模块执行，不算子模块的依赖，否则会造出大量假环。
        """
        hit = []
        parts = base.split(".")
        for size in range(1, len(parts) + 1):
            prefix = ".".join(parts[:size])
            if prefix in packages and prefix not in ancestors:
                hit.append(prefix)
        if base in modules:
            hit.append(base)
        if from_import:
            for name in names:
                if f"{base}.{name}" in modules:
                    hit.append(f"{base}.{name}")
        return hit

    info = {}
    for path in files:
        rel = path.relative_to(root).as_posix()
        text = path.read_text(encoding="utf-8")
        me = module_of(path)
        parts = me.split(".")
        ancestors = {".".join(parts[:size]) for size in range(1, len(parts))}
        is_package = path.name == "__init__.py"
        top, deferred, external = set(), set(), set()
        for scope, _lineno, base, level, from_import, names in collect(ast.parse(text)):
            resolved = resolve(base, level, me, is_package)
            if resolved is None:
                if not level and base:
                    external.add(base.split(".")[0])
                continue
            for target in targets(resolved, names, from_import, ancestors):
                if target != me:
                    (top if scope == "module" else deferred).add(target)
        info[rel] = {
            "module": module_of(path),
            "lines": len(text.splitlines()),
            "top": sorted(top),
            "deferred": sorted(deferred),
            "external": sorted(external),
            "excluded": excluded.get(rel),
            "partial": partial.get(rel),
        }

    by_module = {data["module"]: rel for rel, data in info.items()}
    incoming = defaultdict(set)
    for rel, data in info.items():
        for target in data["top"]:
            incoming[by_module[target]].add(rel)

    # 层级：只看导入期依赖，环内节点单独标记。
    level_of = {}

    def depth(rel: str, stack: tuple) -> int | None:
        if rel in level_of:
            return level_of[rel]
        if rel in stack:
            return None
        values = []
        for target in info[rel]["top"]:
            result = depth(by_module[target], stack + (rel,))
            if result is None:
                return None
            values.append(result)
        level_of[rel] = 0 if not values else max(values) + 1
        return level_of[rel]

    cyclic = {rel for rel in info if depth(rel, ()) is None}

    # 可达性：从入口出发，沿全部 import 走，不进入被排除的文件。
    reach, queue = set(), [entry]
    while queue:
        rel = queue.pop()
        if rel in reach or rel in excluded or rel not in info:
            continue
        reach.add(rel)
        for target in info[rel]["top"] + info[rel]["deferred"]:
            queue.append(by_module[target])

    ordered = sorted(info, key=lambda r: (level_of.get(r, 999), r))
    return {
        "entry": entry,
        "source_pkg": source_pkg,
        "excluded": excluded,
        "partial": partial,
        "files": [
            {
                "path": rel,
                "module": info[rel]["module"],
                "lines": info[rel]["lines"],
                "level": level_of.get(rel),
                "cyclic": rel in cyclic,
                "reachable": rel in reach,
                "excluded": info[rel]["excluded"],
                "partial": info[rel]["partial"],
                "imports_top": info[rel]["top"],
                "imports_deferred": info[rel]["deferred"],
                "imports_external": info[rel]["external"],
                "imported_by": sorted(incoming.get(rel, [])),
            }
            for rel in ordered
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    parser.add_argument("--source-dir", default="app", help="源码目录（相对根目录）")
    parser.add_argument("--entry", default=None, help="入口文件（相对根目录），默认 <source-dir>/main.py")
    parser.add_argument("--exclude", action="append", default=[], help="整文件不迁：路径=原因，可重复")
    parser.add_argument("--partial", action="append", default=[], help="部分迁：路径=去掉什么，可重复")
    parser.add_argument("--out-dir", default=None, help="输出目录，默认 <root>/migration")
    parser.add_argument("--baseline", default="", help="基线提交号，只写进报告抬头")
    parser.add_argument("--no-git", action="store_true", help="不按 git 入库文件筛选，扫描目录下全部 .py")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    source_dir = args.source_dir.strip("/")
    entry = args.entry or f"{source_dir}/main.py"
    excluded = parse_pairs(args.exclude)
    partial = parse_pairs(args.partial)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else root / "migration"

    doc = build(root, source_dir, entry, excluded, partial, no_git=args.no_git)
    files = doc["files"]
    by_path = {f["path"]: f for f in files}
    reachable = [f["path"] for f in files if f["reachable"]]
    level_of = {f["path"]: f["level"] for f in files}
    cyclic = {f["path"] for f in files if f["cyclic"]}
    incoming = {f["path"]: set(f["imported_by"]) for f in files}

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "depmap.json").write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")

    total = sum(f["lines"] for f in files)
    migrated_lines = sum(by_path[r]["lines"] for r in reachable)
    unreachable = sorted(f["path"] for f in files if not f["reachable"] and f["path"] not in excluded)
    baseline = f"，对应基线提交 `{args.baseline}`" if args.baseline else ""

    lines = [
        "# Python 基线依赖图",
        "",
        f"由 `depmap.py` 生成{baseline}。只读分析，不执行项目代码。",
        "",
        "层级含义：只看模块导入期的依赖。0 表示不依赖本项目其他模块，数字越大越靠上层。"
        "“环”表示模块导入期互相依赖（Python 靠函数内延迟导入化解）。",
        "",
        "## 概览",
        "",
        f"- `{source_dir}/` 下 Python 文件：{len(files)} 个，共 {total} 行",
        f"- 从入口 `{entry}` 可达、需要迁移的文件：{len(reachable)} 个，共 {migrated_lines} 行",
        f"- 整文件不迁：{len(excluded)} 个，共 {sum(by_path[r]['lines'] for r in excluded if r in by_path)} 行",
        f"- 不可达且未被显式排除的文件：{len(unreachable)} 个",
        "",
        "## 按目录汇总",
        "",
        "| 目录 | 文件数 | 行数 | 层级范围 | 整文件不迁 | 不可达 |",
        "| --- | ---: | ---: | --- | ---: | ---: |",
    ]
    packages_summary = defaultdict(lambda: {"files": 0, "lines": 0, "levels": set(), "excluded": 0, "unreachable": 0})
    for f in files:
        summary = packages_summary[f["path"].rsplit("/", 1)[0]]
        summary["files"] += 1
        summary["lines"] += f["lines"]
        summary["levels"].add("环" if f["path"] in cyclic else str(f["level"]))
        if f["path"] in excluded:
            summary["excluded"] += 1
        if not f["reachable"]:
            summary["unreachable"] += 1
    for pkg in sorted(packages_summary):
        summary = packages_summary[pkg]
        numbers = sorted(int(v) for v in summary["levels"] if v.isdigit())
        span = f"{numbers[0]}–{numbers[-1]}" if numbers else ""
        if "环" in summary["levels"]:
            span = (span + "，含环").lstrip("，")
        lines.append(f"| `{pkg}` | {summary['files']} | {summary['lines']} | {span} | {summary['excluded']} | {summary['unreachable']} |")
    lines += ["", "## 按层级排列（需要迁移的文件）", ""]
    current = None
    for f in files:
        if not f["reachable"]:
            continue
        if f["level"] != current:
            current = f["level"]
            lines += ["", f"### 层级 {current if current is not None else '环内'}", ""]
        note = ""
        if f["path"] in partial:
            note = f"（部分迁：{partial[f['path']]}）"
        elif f["path"] in cyclic:
            note = "（在导入期环内）"
        lines.append(f"- `{f['path']}` — {f['lines']} 行{note}")
    lines += ["", "## 整文件不迁", "", "| 文件 | 行数 | 原因 |", "| --- | ---: | --- |"]
    for rel in sorted(excluded):
        if rel in by_path:
            lines.append(f"| `{rel}` | {by_path[rel]['lines']} | {excluded[rel]} |")
    lines += ["", "## 不可达的文件", ""]
    lines += [f"- `{rel}` — {by_path[rel]['lines']} 行" for rel in unreachable] or ["（无）"]
    hubs = sorted(((len(incoming[rel]), rel) for rel in reachable), reverse=True)[:12]
    lines += ["", "## 被依赖最多的文件（前 12）", "", "| 文件 | 直接依赖它的文件数 |", "| --- | ---: |"]
    lines += [f"| `{rel}` | {count} |" for count, rel in hubs]
    (out_dir / "dependency-map.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"files={len(files)} total_lines={total} reachable={len(reachable)} reachable_lines={migrated_lines} "
          f"excluded={len(excluded)} unreachable={len(unreachable)} cyclic={len(cyclic)}")


if __name__ == "__main__":
    main()
