#!/usr/bin/env python3
"""Move methods of a class into a component class, leaving one-line delegators (phase 3, R2/R6).

    tools/refactor_extract.py SOURCE CLASS ACCESSOR COMPONENT_MODULE COMPONENT_CLASS METHOD [METHOD …] [--dry-run]

* Each method's text moves **verbatim** into ``COMPONENT_CLASS`` (appended to ``COMPONENT_MODULE``, which must
  exist and end with that class), with exactly two kinds of change, located from the AST (not by text search):
  ``self`` → ``self._tab`` (the receiver), and every module-level name of SOURCE the body reads →
  ``self._g.<name>`` (the source module, looked up at call time, so ``patch("ophion.<source>.<name>")`` still
  intercepts and shared objects stay the same object).
* In SOURCE the method keeps its ``def`` lines (name, signature, annotations) and gets a one-line body
  ``return <ACCESSOR>(self).<method>(<the same arguments>)``; the docstring moves with the body.
* A name the method binds in its own scope (a parameter, an assignment) is local everywhere in it and is left
  alone, even when the module has a name of the same spelling (e.g. a parameter ``signal``).
* Refused (exit 2, nothing written): decorated methods, ``global`` / ``nonlocal``, a module name that is bound
  only in a nested scope of the method but read in it (ambiguous), ``super()`` / ``__class__``, and a method whose first
  parameter is not ``self``.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple


# Put on a ``def`` line in SOURCE when its parameter shadows a module only components still read (F811 is then a
# false positive there); it does not apply to the moved copy.
NOQA_F811 = "  # noqa: F811 (the module is read by components as self._g)"


def module_names(tree: ast.Module) -> Set[str]:
    names: Set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for sub in ast.walk(target):
                    if isinstance(sub, ast.Name):
                        names.add(sub.id)
        elif isinstance(node, (ast.If, ast.Try)):
            for sub in ast.walk(node):
                if isinstance(sub, (ast.Import, ast.ImportFrom)):
                    for alias in sub.names:
                        names.add((alias.asname or alias.name).split(".")[0])
                elif isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    names.add(sub.id)
    return names


def bound_names(func: ast.FunctionDef) -> Set[str]:
    """Every name bound anywhere inside ``func`` (its parameters, nested scopes included)."""

    bound: Set[str] = set()
    for node in ast.walk(func):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            args = node.args
            for arg in args.posonlyargs + args.args + args.kwonlyargs:
                bound.add(arg.arg)
            if args.vararg:
                bound.add(args.vararg.arg)
            if args.kwarg:
                bound.add(args.kwarg.arg)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node is not func:
                bound.add(node.name)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            bound.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            for alias in node.names:
                bound.add((alias.asname or alias.name).split(".")[0])
        elif isinstance(node, ast.ExceptHandler) and node.name:
            bound.add(node.name)
        elif isinstance(node, ast.ClassDef):
            bound.add(node.name)
    return bound


def own_scope_names(func: ast.FunctionDef) -> Set[str]:
    """Names bound in ``func``'s own scope (its parameters and assignments outside nested scopes): Python makes
    them local everywhere in the function, so a read of one is never the module's name of the same spelling."""

    args = func.args
    own: Set[str] = {a.arg for a in args.posonlyargs + args.args + args.kwonlyargs}
    own.update(a.arg for a in (args.vararg, args.kwarg) if a is not None)
    stack: List[ast.AST] = list(func.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            own.add(node.name)  # the name is bound here; its body is another scope
            continue
        if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            continue
        if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
            own.add(node.id)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            own.update((alias.asname or alias.name).split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ExceptHandler) and node.name:
            own.add(node.name)
        elif isinstance(node, ast.NamedExpr) and isinstance(node.target, ast.Name):
            own.add(node.target.id)
        stack.extend(ast.iter_child_nodes(node))
    return own


def char_col(line: str, byte_col: int) -> int:
    return len(line.encode("utf-8")[:byte_col].decode("utf-8"))


def delegator_call(func: ast.FunctionDef, attr: str) -> str:
    args = func.args
    parts: List[str] = []
    for arg in (args.posonlyargs + args.args)[1:]:
        parts.append(arg.arg)
    if args.vararg:
        parts.append("*" + args.vararg.arg)
    for arg in args.kwonlyargs:
        parts.append(f"{arg.arg}={arg.arg}")
    if args.kwarg:
        parts.append("**" + args.kwarg.arg)
    return f"return {attr}(self).{func.name}({', '.join(parts)})"


def extract(source: Path, cls_name: str, attr: str, comp_module: Path, comp_cls: str, methods: List[str],
            dry_run: bool = False) -> Tuple[int, int]:
    text = source.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tree = ast.parse(text)
    globals_ = module_names(tree)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == cls_name)
    by_name: Dict[str, ast.FunctionDef] = {}
    for item in cls.body:
        if isinstance(item, ast.FunctionDef) and item.name in methods:
            if item.name in by_name:
                raise SystemExit(f"refused: {item.name} is defined twice (a property pair?)")
            by_name[item.name] = item
    missing = [m for m in methods if m not in by_name]
    if missing:
        raise SystemExit(f"refused: not methods of {cls_name}: {missing}")

    comp_names = module_names(ast.parse(comp_module.read_text(encoding="utf-8")))
    moved_blocks: List[str] = []
    replacements: List[Tuple[int, int, List[str]]] = []  # (start line idx, end line idx exclusive, new lines)
    for name in methods:
        func = by_name[name]
        if func.decorator_list:
            raise SystemExit(f"refused: {name} is decorated")
        params = func.args.posonlyargs + func.args.args
        if not params or params[0].arg != "self":
            raise SystemExit(f"refused: {name}: first parameter is not self")
        bound = bound_names(func)
        own = own_scope_names(func)
        signature = set()  # nodes of defaults and annotations: evaluated at definition time, left as written
        for part in [func.returns, *func.args.defaults, *func.args.kw_defaults,
                     *[a.annotation for a in func.args.posonlyargs + func.args.args + func.args.kwonlyargs],
                     func.args.vararg and func.args.vararg.annotation, func.args.kwarg and func.args.kwarg.annotation]:
            if part is not None:
                signature.update(id(sub) for sub in ast.walk(part))
        for part in [*func.args.defaults, *func.args.kw_defaults]:
            for sub in ast.walk(part) if part is not None else ():
                if isinstance(sub, ast.Name) and sub.id in globals_ and sub.id not in comp_names:
                    raise SystemExit(f"refused: {name}: default value uses {sub.id}; import it in {comp_module}")
        edits: List[Tuple[int, int, int, str]] = []  # (line no, char col, length, replacement)
        for node in ast.walk(func):
            if id(node) in signature:
                continue
            if isinstance(node, (ast.Global, ast.Nonlocal)):
                raise SystemExit(f"refused: {name} uses global/nonlocal")
            if isinstance(node, ast.Name) and node.id in ("super", "__class__"):
                raise SystemExit(f"refused: {name} uses {node.id}")
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
                line = lines[node.lineno - 1]
                col = char_col(line, node.col_offset)
                if node.id == "self":
                    edits.append((node.lineno, col, 4, "self._tab"))
                elif node.id in globals_ and node.id not in own:
                    if node.id in bound:  # bound only in a nested scope, read here: which one is meant is unclear
                        raise SystemExit(f"refused: {name}: {node.id} is a module name and also bound inside")
                    edits.append((node.lineno, col, len(node.id), f"self._g.{node.id}"))
        start = func.lineno - 1
        end = func.end_lineno
        block = lines[start:end]
        new_block = list(block)
        for lineno, col, length, replacement in sorted(edits, key=lambda e: (e[0], -e[1])):
            i = lineno - 1 - start
            old = new_block[i]
            assert old[col:col + length] in ("self", replacement.split(".")[-1]), (name, old, col)
            new_block[i] = old[:col] + replacement + old[col + length:]
        moved_blocks.append("".join(new_block).replace(NOQA_F811, ""))
        first_body = func.body[0]
        header_end = first_body.lineno - 1  # the def lines (and any comment lines) end before the first statement
        while header_end > start + 1 and not lines[header_end - 1].strip():
            header_end -= 1
        header = lines[start:header_end]
        if not header or not header[0].lstrip().startswith("def "):
            raise SystemExit(f"refused: {name}: cannot find its def line")
        body_indent = " " * (func.col_offset + 4)
        replacements.append((start, end, header + [f"{body_indent}{delegator_call(func, attr)}\n"]))

    out = list(lines)
    for start, end, new in sorted(replacements, key=lambda r: -r[0]):
        out[start:end] = new
    comp_text = comp_module.read_text(encoding="utf-8")
    comp_tree = ast.parse(comp_text)
    if not comp_tree.body or not isinstance(comp_tree.body[-1], ast.ClassDef) or comp_tree.body[-1].name != comp_cls:
        raise SystemExit(f"refused: {comp_module} must end with class {comp_cls}")
    addition = "".join("\n" + block for block in moved_blocks)
    new_comp = comp_text.rstrip("\n") + "\n" + addition
    if not dry_run:
        source.write_text("".join(out), encoding="utf-8")
        comp_module.write_text(new_comp, encoding="utf-8")
    return len(lines) - len(out), len(new_comp.splitlines()) - len(comp_text.splitlines())


def main(argv: List[str]) -> int:
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    source, cls, attr, comp_module, comp_cls, *methods = argv
    removed, added = extract(Path(source), cls, attr, Path(comp_module), comp_cls, methods, dry)
    print(f"refactor_extract: {len(methods)} methods; {source} -{removed} lines; {comp_module} +{added} lines")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
