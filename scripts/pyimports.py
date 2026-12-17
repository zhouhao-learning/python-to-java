#!/usr/bin/env python3
"""盘点源码用到的第三方库：每个库在可达代码里的导入语句数、用到的文件、requirements 里锁定的版本。
只读分析：只解析源码，不执行项目代码。输出是“依赖映射调研”（Python 库 → Java 方案）的输入。

用法：
  python pyimports.py --root <仓库根目录> [--source-dir app] [--entry app/main.py] \
      [--requirements requirements.txt] [--exclude 路径=原因 ...] \
      [--out-dir migration] [--no-git]

输出：<out-dir>/libraries.md 与 <out-dir>/libraries.json。
可达性沿用 depmap 的算法（从入口沿 import 走，不进入被排除的文件）。
"""
from __future__ import annotations

import argparse
import ast
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from depmap import build, parse_pairs  # noqa: E402

# import 名与发行包名不同的常见库（requirements 里写的是右边）。
ALIASES = {
    "docx": "python-docx", "dotenv": "python-dotenv", "pdfminer": "pdfminer-six", "PIL": "pillow",
    "sklearn": "scikit-learn", "cv2": "opencv-python", "yaml": "pyyaml", "fitz": "pymupdf",
    "python_multipart": "python-multipart", "multipart": "python-multipart", "dateutil": "python-dateutil",
    "Crypto": "pycryptodome", "win32com": "pywin32", "win32api": "pywin32", "win32con": "pywin32",
    "win32file": "pywin32", "pywin32": "pywin32", "levenshtein": "python-Levenshtein",
    "docx_shared": "python-docx", "magic": "python-magic", "gunicorn": "gunicorn",
    "psycopg2": "psycopg2-binary", "serial": "pyserial", "certifi": "certifi", "cryptography": "cryptography",
    "google": "google-cloud", "azure": "azure", "boto3": "boto3", "botocore": "boto3",
}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) or {
    "abc", "asyncio", "base64", "collections", "concurrent", "contextlib", "contextvars", "copy", "dataclasses",
    "datetime", "decimal", "enum", "functools", "glob", "hashlib", "heapq", "io", "itertools", "json", "logging",
    "math", "multiprocessing", "os", "pathlib", "re", "shutil", "signal", "socket", "stat", "string", "struct",
    "subprocess", "sys", "tempfile", "threading", "time", "traceback", "types", "typing", "unicodedata", "urllib",
    "uuid", "warnings", "zipfile",
}


def norm(name: str) -> str:
    return name.lower().replace("_", "-").replace(".", "-")


def read_requirements(path: Path) -> dict[str, str]:
    """`name==version` 一行一个；忽略注释、空行、`-r`、`-e` 等选项行；extras 与环境标记去掉。"""
    pins: dict[str, str] = {}
    if not path.exists():
        return pins
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line or line.startswith(("-", "git+", "http://", "https://")):
            continue
        for sep in ("==", ">=", "<=", "~=", "!=", " @ "):
            if sep in line:
                name, version = line.split(sep, 1)
                pins[norm(name.split("[", 1)[0].strip())] = version.split(";")[0].strip() or sep
                break
        else:
            pins[norm(line.split("[", 1)[0].strip())] = "未锁版本"
    return pins


def pinned_for(import_name: str, pins: dict[str, str]) -> str | None:
    candidates = [norm(import_name), norm(ALIASES.get(import_name, import_name))]
    for key in candidates:
        if key in pins:
            return pins[key]
    n = norm(import_name)
    for key, version in pins.items():
        if key in (f"python-{n}", f"py-{n}") or key.rstrip("-binary") == n or key.replace("-six", "") == n:
            return version
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    parser.add_argument("--source-dir", default="app", help="源码目录（相对根目录）")
    parser.add_argument("--entry", default=None, help="入口文件（相对根目录），默认 <source-dir>/main.py")
    parser.add_argument("--requirements", default="requirements.txt", help="依赖清单文件（相对根目录）")
    parser.add_argument("--exclude", action="append", default=[], help="整文件不迁：路径=原因，可重复")
    parser.add_argument("--out-dir", default=None, help="输出目录，默认 <root>/migration")
    parser.add_argument("--no-git", action="store_true", help="不按 git 入库文件筛选，扫描目录下全部 .py")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    source_dir = args.source_dir.strip("/")
    entry = args.entry or f"{source_dir}/main.py"
    excluded = parse_pairs(args.exclude)
    out_dir = Path(args.out_dir).resolve() if args.out_dir else root / "migration"
    pins = read_requirements(root / args.requirements)
    doc = build(root, source_dir, entry, excluded, {}, no_git=args.no_git)
    source_pkg = doc["source_pkg"]
    local_tops = {p.stem for p in (root / source_dir).glob("*.py")} | {p.name for p in (root / source_dir).iterdir() if p.is_dir()}

    third = defaultdict(lambda: {"imports": 0, "files": set(), "reachable_imports": 0, "reachable_files": set(), "sample": []})
    std = defaultdict(lambda: {"imports": 0, "files": set(), "reachable_imports": 0, "reachable_files": set()})
    for f in doc["files"]:
        path = root / f["path"]
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names = [node.module]
            for name in names:
                top = name.split(".")[0]
                if top == source_pkg or top in local_tops:
                    continue
                bucket = std if top in STDLIB else third
                b = bucket[top]
                b["imports"] += 1
                b["files"].add(f["path"])
                if f["reachable"]:
                    b["reachable_imports"] += 1
                    b["reachable_files"].add(f["path"])
                    if bucket is third and len(b["sample"]) < 5:
                        b["sample"].append(f"{f['path']}:{node.lineno}")

    reachable_third = {k: v for k, v in third.items() if v["reachable_files"]}
    unreachable_third = {k: v for k, v in third.items() if not v["reachable_files"]}
    reachable_std = {k: v for k, v in std.items() if v["reachable_files"]}
    used_pins = {pinned_for(k, pins) for k in reachable_third} | {norm(ALIASES.get(k, k)) for k in reachable_third}
    unused_pins = {k: v for k, v in pins.items() if k not in used_pins}

    rows = []
    lines = [
        "# Python 第三方库盘点",
        "",
        "由 `pyimports.py` 生成。只读分析，不执行项目代码。可达性沿用 depmap 的算法"
        "（从入口沿 import 走，不进入被排除的文件）。",
        "",
        f"- 入口 `{entry}`；依赖清单 `{args.requirements}` 里锁定 {len(pins)} 个包",
        f"- 可达代码用到的第三方库：{len(reachable_third)} 个；标准库模块：{len(reachable_std)} 个",
        f"- 依赖清单里声明、可达代码没用到：{len(unused_pins)} 个",
        "",
        "## 可达代码用到的第三方库（每一行都要在依赖映射表里有一个 Java 方案）",
        "",
        "| 库（import 名） | 锁定版本 | 可达文件数 | 导入语句数 | 用到它的文件（前 5 处） |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for name, b in sorted(reachable_third.items(), key=lambda kv: (-len(kv[1]["reachable_files"]), kv[0])):
        version = pinned_for(name, pins) or "（未在依赖清单里）"
        lines.append(f"| `{name}` | {version} | {len(b['reachable_files'])} | {b['reachable_imports']} | {'; '.join(b['sample'])} |")
        rows.append({"import": name, "version": version, "reachable_files": sorted(b["reachable_files"]),
                     "imports": b["reachable_imports"], "sample": b["sample"]})
    lines += ["", "## 可达代码用到的标准库模块（Java 版要逐个决定：JDK 等价物 / pycompat 自写 / 逐句移植）", "",
              "| 模块 | 可达文件数 | 导入语句数 |", "| --- | ---: | ---: |"]
    for name, b in sorted(reachable_std.items(), key=lambda kv: (-len(kv[1]["reachable_files"]), kv[0])):
        lines.append(f"| `{name}` | {len(b['reachable_files'])} | {b['reachable_imports']} |")
    if unreachable_third:
        lines += ["", "## 只有不可达代码用到的第三方库（不迁）", "",
                  "| 库 | 文件数 | 导入语句数 |", "| --- | ---: | ---: |"]
        for name, b in sorted(unreachable_third.items()):
            lines.append(f"| `{name}` | {len(b['files'])} | {b['imports']} |")
    if unused_pins:
        lines += ["", "## 依赖清单里声明、可达代码没直接用到的（传递依赖、不可达代码或工具；Java 版通常不需要）", ""]
        lines += [f"- `{k}` {v}" for k, v in sorted(unused_pins.items())]
    missing = [k for k in reachable_third if pinned_for(k, pins) is None]
    if missing:
        lines += ["", "## 可达代码导入、依赖清单里却没声明的（先弄清楚它从哪来）", ""]
        lines += [f"- `{k}`" for k in sorted(missing)]

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "libraries.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (out_dir / "libraries.json").write_text(json.dumps({
        "entry": entry, "third_party_reachable": rows,
        "stdlib_reachable": sorted(reachable_std), "third_party_unreachable": sorted(unreachable_third),
        "pins": pins, "pins_unused_by_reachable": sorted(unused_pins),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"third_party_reachable={len(reachable_third)} stdlib_reachable={len(reachable_std)} "
          f"third_party_unreachable={len(unreachable_third)} pins={len(pins)} pins_unused={len(unused_pins)}")


if __name__ == "__main__":
    main()
