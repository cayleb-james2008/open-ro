"""The screens ask, the server answers. A request nobody knows, or with the wrong things in it, does nothing at all."""

from __future__ import annotations

from .trees import called, problem

KIND = {str: "string", bool: "boolean", int: "number", float: "number"}


def check(place, flow) -> list:
    known = {name: asks for kind, name, _, asks in flow.offers.values() if kind == "requests"}
    if not place.has_core or not known or flow.vague:
        return []
    out = []
    for file in place.on("client", "shared"):
        # core.ask(...), or a name it was given: local ask = core.ask. Not a function of the file's own called ask.
        short = {name for step in file.nodes if step.kind == "local" for name, value in zip(step.names, step.values)
                 if value.kind == "index" and called(value) == "ask"}
        for node in file.nodes if file.owner != "core" else ():
            if node.kind != "call" or not node.args or node.args[0].kind != "const" or not (
                    called(node) == "ask" if node.to.kind == "index" else called(node) in short):
                continue
            name, *given = node.args
            if name.value not in known:
                close = next((one for one in known if one.lower() == str(name.value).lower()), None)
                out.append(problem(file, node.line, 2, f'This asks the server for "{name.value}", but the server has '
                                   "no request with that name. Nothing will happen.",
                                   f'write "{close}", with the same big and small letters.' if close else
                                   "use a name from requests in src/server/Game, or add it there."))
                continue
            args = known[name.value].get("args")
            kinds = [str(part.const) for part in (args.parts or {}).values()] if args else []
            if given and given[-1].kind in ("call", "dots"):
                continue  # may be any number of things
            least = max((number for number, kind in enumerate(kinds, 1) if not kind.endswith("?")), default=0)
            wrong = next((number for number, (arg, kind) in enumerate(zip(given, kinds), 1)
                          if arg.kind == "const" and arg.value is not None and KIND.get(type(arg.value)) != {
                              "integer": "number"}.get(kind.rstrip("?"), kind.rstrip("?"))), None)
            if not least <= len(given) <= len(kinds) or wrong:
                want = ", ".join(kinds) or "nothing"
                out.append(problem(file, node.line, 2, f'"{name.value}" is asked for with the wrong things, so the '
                                   f'server throws it away. It wants: {want}.', "send exactly that, in that order, or "
                                   "change args in the request."))
    return out
