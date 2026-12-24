"""ORIGINAL name of an action just imported from glTF. PURE, no `bpy` import, so it can be tested outside Blender.

WHY IT IS NEEDED. Action names in Blender are a GLOBAL namespace. The second glTF character in the same scene
imports exactly the names the first one already took (`idle`, `walk`, …), and Blender SILENTLY renames them to
`idle.001`, `walk.001`. `gltf_action_pool` (build_scene) already restricts the lookup to the actions of
THIS IMPORT, which is right, but it keys them by the ACTUAL name, while the archetype's `clip_actions` looks up
by the ORIGINAL name in the file. So the second glTF character could not find its own `idle`. Hit for real on
2026-09-28, scene 3 of `examples/stage3d-mesh-3scenes.json` (`ba` then `co-be`, both Kenney meshes):
`build_talk_actions` blew up for lack of `idle`, after 1 hour 43 minutes of rendering the first two scenes.
Every earlier script had at most one glTF character per scene (mannequins go through `figure_builder`, not
through this pool), so the bug lay dormant.

HOW. Only strip the `.NNN` suffix (exactly three digits, the form Blender uses to deduplicate names) and only
on the list of actions that THIS VERY import just created: the original name is the name in the .glb file. If
the file itself has two actions that collide once the suffix is stripped (e.g. `walk` and `walk.001` really are
two different clips), the name that is already correct verbatim takes priority; if two names both CARRY a suffix
and share a root, it blows up: guessing here means attaching the wrong clip to a character while the run still
"succeeds".
"""

from __future__ import annotations

import re

_DUPLICATE_SUFFIX = re.compile(r"^(?P<base>.+)\.\d{3}$")


class ActionNameError(ValueError):
    pass


def by_original_name(actual_name: list[str]) -> dict[str, str]:
    """`{original name in the file: actual name Blender gave it}` for the actions of ONE import.

    A name without a `.NNN` suffix is its own original. A name with a suffix has the part before the suffix as
    its original, unless that part is already the actual name of another action in the same import (the file
    ships both `walk` and `walk.001`): then it is kept verbatim, because `walk.001` is a real name in the file,
    not one Blender changed.
    """
    out: dict[str, str] = {}
    exact_names = set(actual_name)
    for item_name in actual_name:
        m = _DUPLICATE_SUFFIX.match(item_name)
        base = item_name if m is None or m.group("base") in exact_names else m.group("base")
        if base in out and out[base] != item_name:
            raise ActionNameError(
                f"two actions from the same import reduce to the same base name {base!r}: {out[base]!r} and {item_name!r}"
            )
        out[base] = item_name
    return out
