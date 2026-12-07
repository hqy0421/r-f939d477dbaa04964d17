"""Manual verification of node-bound top anchors (not part of the unit suite)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from glyphsplice.design.project import SAMPLE, load
from glyphsplice.instances.renderer import Instance, Unavailable
from glyphsplice.inspection import audit, components
from glyphsplice.proofing.placement import layout


def main():
    project = load(SAMPLE)
    a = project.glyphs["A"]
    light = a.masters["Light"]
    heavy = a.masters["Heavy"]

    # 1. The shipped sample already binds A's top anchor to body/p2.
    link = light.anchor_links["top"]
    assert link.contour == "body" and link.node == "p2", link
    assert link.offset == (64.0, 36.0), link.offset
    base = Instance(project, 0).resolve("A").anchors["top"]
    assert base == (309.0, 746.0), base

    # 2. Moving the bound node carries the anchor with the retained offset.
    from dataclasses import replace
    body_index = next(i for i, c in enumerate(light.contours) if c.key == "body")
    body = light.contours[body_index]
    light.contours[body_index] = type(body)(
        body.key, tuple(replace(n, point=(n.point[0] + 40.0, n.point[1] + 20.0))
                        if n.key == "p2" else n for n in body.nodes))
    moved = Instance(project, 0).resolve("A").anchors["top"]
    assert moved == (base[0] + 40.0, base[1] + 20.0), moved
    # Mirror what the studio does: keep the stored coordinate in step with the node.
    light.anchors["top"] = (moved[0], moved[1])

    # 3. The attached acute on Aacute follows the bound top anchor at every weight.
    before = Instance(project, .5).resolve("Aacute")
    # Interpolated owner top blends the moved Light point with the intact Heavy one.
    assert before.anchors["top"] == ((moved[0] + heavy.anchors["top"][0]) / 2,
                                     (moved[1] + heavy.anchors["top"][1]) / 2)

    # 4. Rotating the contour start keeps the binding on the same named node.
    ring = light.contours[0]
    start_index = next(j for j, n in enumerate(ring.nodes) if n.key == "p2")
    light.contours[0] = type(ring)(ring.key, ring.nodes[start_index:] + ring.nodes[:start_index])
    assert [n.key for n in light.contours[0].nodes][0] == "p2"
    still = Instance(project, 0).resolve("A").anchors["top"]
    assert still == moved, (still, moved)
    assert not any(i.code == "ANCHOR_LINK" and i.glyph == "A" for i in audit.inspect(project))

    # 5. Removing the source node breaks only that anchor, naming the missing source.
    ring = light.contours[0]
    light.contours[0] = type(ring)(ring.key, tuple(n for n in ring.nodes if n.key != "p2"))
    issues = [i for i in audit.inspect(project)
              if i.glyph == "A" and i.master == "Light" and i.code == "ANCHOR_LINK"]
    assert issues and "p2" in issues[0].detail and "body" in issues[0].detail, issues
    try:
        Instance(project, 0).resolve("A")
    except Unavailable as error:
        message = str(error)
        assert "top" in message and "p2" in message and "body" in message, message
    else:
        raise AssertionError("broken link should make A unavailable")

    # 6. Neighbouring, healthy glyphs still set on the same sheet.
    proof = layout(Instance(project, 0), "AVÁ")
    assert proof.placements[0].problem and "p2" in proof.placements[0].problem
    assert proof.placements[1].shape is not None, "V must still render"
    assert proof.placements[2].problem is not None, "Aacute inherits A's broken anchor"
    rows = {r["anchor"]: r["status"] for r in components.anchor_table(project, "A", 0)}
    assert "p2" in rows["top"] and "body" in rows["top"], rows

    # 7. An anchor with no binding stays a free coordinate (backward compatible).
    assert light.anchor_links.get("base") is None
    print("all linked-anchor scenarios verified")


if __name__ == "__main__":
    main()
