"""Read-only inventory of literal res:// references and on-disk project budgets."""
import argparse
import hashlib
import json
import os
import re
from collections import defaultdict, deque
from pathlib import Path, PurePosixPath

TEXT = {".godot", ".tscn", ".tres", ".gd", ".gdshader", ".gdshaderinc", ".cs"}
REF = re.compile(r"""["']\*?res://([^"'\r\n]+)["']""")
SKIP = {".git", ".godot", ".svn", ".hg", ".import", "node_modules", "__pycache__"}


def inventory(root):
    for base, dirs, names in os.walk(root):
        directory = Path(base)
        if ".gdignore" in names or (directory != root and "project.godot" in names):
            dirs.clear()
            continue
        dirs[:] = sorted(n for n in dirs if n not in SKIP and not n.startswith(".")
                         and not (directory/n).is_symlink() and not getattr(directory/n, "is_junction", lambda: False)())
        for name in sorted(names):
            p = directory/name
            if name.startswith(".") or p.is_symlink() or p.suffix.lower() in {".uid", ".import"}:
                continue
            yield p.relative_to(root).as_posix(), p


def scan(root, entry, threshold):
    paths = dict(inventory(root))
    sizes = {k: v.stat().st_size for k, v in paths.items()}
    if entry not in paths:
        raise ValueError("Unknown entry. Use exact res:// path")
    folded = defaultdict(list)
    by_size = defaultdict(list)
    by_ext = defaultdict(int)
    for k, p in paths.items():
        folded[k.casefold()].append(k)
        by_size[sizes[k]].append(k)
        by_ext[p.suffix.lower() or "(none)"] += sizes[k]
    groups = []
    for size, names in by_size.items():
        if len(names) < 2 or size < threshold:
            continue
        hashes = defaultdict(list)
        for k in names:
            with paths[k].open("rb") as file:
                hashes[hashlib.file_digest(file, "sha256").hexdigest()].append(k)
        groups.extend({"paths": group, "bytes_each": size, "sha256": key}
                      for key, group in hashes.items() if len(group) > 1)
    edges = defaultdict(set)
    refs = defaultdict(list)
    unresolved, dynamic, skipped = [], [], []
    for k, path in paths.items():
        if path.suffix.lower() not in TEXT:
            continue
        if sizes[k] > 8*1024**2:
            skipped.append(k)
            continue
        try:
            lines = path.read_text(encoding="utf-8-sig").splitlines()
        except UnicodeError:
            skipped.append(k)
            continue
        for line_num, line in enumerate(lines, 1):
            if line.lstrip().startswith(("#", ";", "//")):
                continue
            for match in REF.finditer(line):
                target = match.group(1).split("::")[0]
                loc = {"file": k, "line": line_num, "target": target}
                if target not in paths:
                    if (not PurePosixPath(target).suffix or target.endswith("/") or "%" in target
                            or "{" in target or line[match.end():].lstrip().startswith("+")):
                        dynamic.append(loc)
                    else:
                        unresolved.append({**loc, "case_candidates": folded.get(target.casefold(), [])})
                    continue
                edges[k].add(target)
                refs[target].append({"file": k, "line": line_num})
    seen = set()
    queue = deque([entry])
    while queue:
        key = queue.popleft()
        if key not in seen:
            seen.add(key)
            queue.extend(sorted(edges[key]-seen))
    for loc in unresolved:
        loc["from_entry"] = loc["file"] in seen

    def row(k):
        return {"path": k, "bytes": sizes[k], "mentioned_from_entry": k in seen,
                "references": refs.get(k, [])}
    return {"entry": entry, "files": len(paths), "source_bytes": sum(sizes.values()),
            "by_extension": by_ext, "mentioned_bytes": sum(sizes[k] for k in seen),
            "largest": [row(k) for k in sorted(paths, key=sizes.get, reverse=True)[:30]],
            "entry_resources": [row(k) for k in sorted(seen, key=lambda x: (-sizes[x], x))],
            "duplicates": groups, "case_collisions": [v for v in folded.values() if len(v)>1],
            "unresolved": unresolved, "dynamic_fragments": dynamic, "skipped_text": skipped,
            "limits": "Literal references only. No deletion inference. Not export size, runtime load or GPU cost."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--entry", default="project.godot")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--hash-min-mib", type=float, default=1)
    args = parser.parse_args()
    root = args.project.resolve()
    if not (root/"project.godot").is_file() or args.out.resolve().is_relative_to(root):
        parser.error("Choose project root and a report outside the project")
    if args.out.exists() or not 0 <= args.hash_min_mib <= 100000:
        parser.error("Check output or threshold")
    result = scan(root, args.entry.removeprefix("res://"), args.hash_min_mib*1024**2)
    with args.out.open("x", encoding="utf8") as file:
        json.dump(result, file, ensure_ascii=False, indent=2)
    print("SOURCE", result["files"], result["source_bytes"], "DUPLICATE_GROUPS",
          len(result["duplicates"]), "REVIEW_LITERALS", len(result["unresolved"]), args.out)


if __name__ == "__main__":
    main()
