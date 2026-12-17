#!/usr/bin/env python3
"""判断 Java 库能不能在选定的 JDK 上跑：读 jar 里每个 .class 的版本号，报出最高值和对应的最低 JDK。
只读分析，不执行任何代码，不需要网络。调研 Java 等价库时用它核对候选库。

用法：
  python javacheck.py --jdk 8 <jar 或目录>...     # 目录会递归找所有 jar
输出：每个 jar 一行：最高 class 主版本号 → 最低 JDK；与 --jdk 不符的标“不兼容”。
      多版本 jar（META-INF/versions/…）里的高版本 class 只在新 JVM 上加载，单独列出，不算不兼容。
"""
from __future__ import annotations

import argparse
import struct
import zipfile
from pathlib import Path

MAJOR_TO_JDK = {45: "1.1", 46: "1.2", 47: "1.3", 48: "1.4", 49: "5", 50: "6", 51: "7", 52: "8", 53: "9", 54: "10",
                55: "11", 56: "12", 57: "13", 58: "14", 59: "15", 60: "16", 61: "17", 62: "18", 63: "19", 64: "20",
                65: "21", 66: "22", 67: "23", 68: "24", 69: "25"}


def class_major(data: bytes) -> int | None:
    if len(data) < 8 or data[:4] != b"\xca\xfe\xba\xbe":
        return None
    return struct.unpack(">H", data[6:8])[0]


def scan(jar: Path) -> tuple[int, int, str, int]:
    """返回 (基础 class 的最高主版本, 多版本目录里的最高主版本, MANIFEST 的 Build-Jdk-Spec, class 总数)。"""
    base_max, mr_max, count = 0, 0, 0
    spec = ""
    with zipfile.ZipFile(jar) as zf:
        for info in zf.infolist():
            name = info.filename
            if name.endswith("MANIFEST.MF") and name.startswith("META-INF/"):
                for line in zf.read(info).decode("utf-8", "replace").splitlines():
                    if line.lower().startswith("build-jdk-spec:"):
                        spec = line.split(":", 1)[1].strip()
                continue
            if not name.endswith(".class") or name.rsplit("/", 1)[-1] == "module-info.class":
                continue  # 模块描述器只被 JDK 9+ 的模块系统读取，JDK 8 根本不看它（Lombok 一类库会带）
            major = class_major(zf.read(info)[:8])
            if major is None:
                continue
            count += 1
            if name.startswith("META-INF/versions/"):
                mr_max = max(mr_max, major)
            else:
                base_max = max(base_max, major)
    return base_max, mr_max, spec, count


def jdk_number(value: str) -> int:
    """'8' / '1.8' / '11' → 8 / 8 / 11。"""
    parts = value.strip().split(".")
    return int(parts[1]) if len(parts) > 1 and parts[0] == "1" else int(parts[0])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--jdk", default="", help="选定的 JDK 主版本，例如 8、11、17；给了就标出 incompatible")
    parser.add_argument("paths", nargs="+", help="jar 文件或含 jar 的目录")
    args = parser.parse_args()

    target = jdk_number(args.jdk) if args.jdk else None
    jars: list[Path] = []
    for p in args.paths:
        path = Path(p)
        if path.is_dir():
            jars += sorted(path.rglob("*.jar"))
        elif path.suffix == ".jar" and path.exists():
            jars.append(path)
        else:
            print(f"找不到：{p}")
    if not jars:
        print("没有找到 jar")
        return
    bad = 0
    for jar in jars:
        base_max, mr_max, spec, count = scan(jar)
        need = MAJOR_TO_JDK.get(base_max, f"?({base_max})")
        verdict = ""
        if target is not None:
            base_jdk = jdk_number(need) if base_max in MAJOR_TO_JDK else None
            if base_jdk is not None and base_jdk > target:
                verdict = f"  需核对：含 JDK {need} 的 class，选定的是 {args.jdk}；以目标 JDK 上真实构建为准"
                bad += 1
            elif mr_max and MAJOR_TO_JDK.get(mr_max) and jdk_number(MAJOR_TO_JDK[mr_max]) > target:
                verdict = f"  可用（多版本 jar 里 JDK {MAJOR_TO_JDK[mr_max]} 的 class 不会被加载）"
        print(f"{jar.name}: class {count} 个，最高主版本 {base_max} → 最低 JDK {need}"
              + (f"；MANIFEST Build-Jdk-Spec {spec}" if spec else "")
              + (f"；多版本部分最高 {mr_max} (JDK {MAJOR_TO_JDK.get(mr_max, '?')})" if mr_max else "")
              + verdict)
    raise SystemExit(1 if bad else 0)


if __name__ == "__main__":
    main()
