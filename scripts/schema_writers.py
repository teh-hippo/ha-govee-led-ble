"""Expose fixed fields and music record layouts that Kaitai 0.11 checks but does not initialise."""

import sys
from pathlib import Path
from typing import Any

import yaml


def class_name(name: str) -> str:
    return "".join(part.capitalize() for part in name.split("_"))


def emit(source: Path, output: Path) -> None:
    schema = yaml.load(source.read_text(), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))  # noqa: S506
    root = class_name(schema["meta"]["id"])
    defaults = []
    for name, definition in [("", schema), *schema.get("types", {}).items()]:
        owner = f"{root}.{class_name(name)}" if name else root
        for field in definition.get("seq", ()):
            if (
                field["id"] in {"padding", "unknown_tail"}
                and isinstance(field.get("size"), int)
                and not ({"if", "type", "repeat", "contents"} & field.keys())
            ):
                defaults.append(f"{owner}.{field['id']} = bytes({field['size']})")
                continue
            if "contents" not in field or "repeat" in field:
                continue
            # A conditional field must remain absent when its condition is false on read.
            prefix = "fixed_" if "if" in field else ""
            defaults.append(f"{owner}.{prefix}{field['id']} = {bytes(field['contents'])!r}")
    if defaults:
        with output.open("a") as generated:
            print("", *defaults, sep="\n", file=generated)
    if source.stem == "effect_bodies":
        fields = schema["types"]["music_body"]["seq"]
        tail = next(field for field in fields if field["id"] == "tail")
        write_layouts(
            output, root, f"{root}.MusicBody", "selectors.Selectors.MusicMode", tail["type"]["cases"], schema["types"]
        )
        return
    bodies = {"": schema} if "seq" in schema else schema.get("types", {})
    if source.stem not in {"bulb_music", "chromatic_music", "compact_music", "counted_palette_music"}:
        if source.parent.name != source.stem:
            return
        # A lamp's own music body is one whose effect list it also owns.
        bodies = {name: body for name, body in bodies.items() if owns_music(body, schema.get("enums", {}))}
    for name, body in bodies.items():
        tail = next((field for field in body["seq"] if field["id"] == "tail"), None)
        if tail is None:
            continue
        owner = f"{root}.{class_name(name)}" if name else root
        enum = f"{root}.{class_name(body.get('params', body['seq'])[0]['enum'])}"
        if name.endswith("_palette"):
            family = class_name(name.removesuffix("_palette"))
            pair = schema["types"][name.removesuffix("_palette") + "_pair"]
            targets = tuple(field["id"] for field in pair["seq"] if field["type"].endswith("_part"))
            with output.open("a") as generated:
                print(f"\n{enum}.single = {root}.{family}", file=generated)
                print(f"{enum}.pair = {root}.{family}Pair", file=generated)
                print(f"{enum}.part = {root}.{family}Part", file=generated)
                print(f"{enum}.targets = {targets!r}", file=generated)
        write_layouts(output, root, owner, enum, tail["type"]["cases"], schema["types"])


def enum_type(root: str, name: str) -> str:
    module, separator, owned = name.partition("::")
    return f"{module}.{class_name(module)}.{class_name(owned)}" if separator else f"{root}.{class_name(name)}"


def owns_music(body: dict[str, Any], enums: dict[str, Any]) -> bool:
    fields = {field["id"] for field in body.get("seq", ())}
    mode = body.get("params", body.get("seq") or [{}])[0].get("enum")
    return {"num_palette", "palette", "tail"} <= fields and mode in enums


def write_layouts(output: Path, root: str, owner: str, enum: str, cases: dict[str, str], types: dict[str, Any]) -> None:
    layouts = []
    for case, record in cases.items():
        fields = {}
        fixed = 0
        colours = 0
        for field in types[record]["seq"]:
            if "contents" in field:
                fixed += len(field["contents"])
                continue
            if field["type"] == "shared_values::rgb":
                colours += 1
                kind = "tuple"
            elif field["type"] == "u1":
                fixed += 1
                kind = enum_type(root, field["enum"]) if "enum" in field else "int"
            else:
                raise ValueError(f"unsupported music parameter: {field}")
            fields[field["id"]] = kind
        names = ", ".join(f"{key!r}: {value}" for key, value in fields.items())
        mode = case.split("::")[-1]
        size = f"{fixed} + {colours} * shared_values.SharedValues().rgb_size" if colours else str(fixed)
        layouts.append(f"    {enum}.{mode}: ({root}.{class_name(record)}, {{{names}}}, {size}),")
    with output.open("a") as generated:
        if not enum.startswith("selectors."):
            print(f"\n{enum}.body = {owner}", file=generated)
        print(f"{owner}.layouts = {{", *layouts, "}", sep="\n", file=generated)


if __name__ == "__main__":
    for path in map(Path, sys.argv[2:]):
        emit(path, Path(sys.argv[1]) / f"{path.stem}.py")
