"""Exercise the studio's node-bound anchor interactions on a synthetic Tk root."""

import tkinter as tk
from dataclasses import replace
from unittest.mock import patch

from glyphsplice.design.project import SAMPLE, load
from glyphsplice.desktop.studio import Studio
from glyphsplice.instances.renderer import Instance


def main():
    root = tk.Tk()
    root.report_callback_exception = lambda _, exception, __: (_ for _ in ()).throw(exception)
    try:
        studio = Studio(root, load(SAMPLE), None)
        root.update()
        studio.glyph_key.set("A")
        studio.master_key.set("Light")
        studio.select_glyph()
        root.update()

        light = studio.draft
        assert light.anchor_links["top"].node == "p2"
        assert light.anchor_links["top"].offset == (64.0, 36.0)

        # Select the bound node, then move it the way a drag commit does.
        body_index = next(i for i, c in enumerate(light.contours) if c.key == "body")
        p2_index = next(j for j, n in enumerate(light.contours[body_index].nodes)
                        if n.key == "p2")
        studio.point = ("node", body_index, p2_index)
        node = light.contours[body_index].nodes[p2_index]
        target = (node.point[0] + 30.0, node.point[1] + 15.0)
        moved = replace(node, point=target)
        ring = light.contours[body_index]
        light.contours[body_index] = type(ring)(
            ring.key, tuple(moved if j == p2_index else n for j, n in enumerate(ring.nodes)))
        studio._follow_node_bindings("body", "p2", target)
        assert light.anchors["top"] == (309 + 30, 746 + 15), light.anchors["top"]
        # The retained offset is untouched.
        assert light.anchor_links["top"].offset == (64.0, 36.0)
        studio.draw_outline()
        root.update()

        # Rotating the contour start leaves the binding on the same node.
        studio.rotate_start()
        assert light.anchor_links["top"].node == "p2"
        assert Instance(studio.project, 0).resolve("A").anchors["top"] == (339.0, 761.0)

        # Bind a different anchor (base) to the selected node, then unbind it.
        studio.anchor.set("base")
        studio.bind_anchor()
        assert light.anchor_links["base"].node == "p2"
        studio.unbind_anchor()
        assert "base" not in light.anchor_links

        # Binding without a node selection is rejected cleanly.
        studio.point = None
        studio.anchor.set("top")
        studio.bind_anchor()
        assert "Select a contour node" in studio.status.get()

        # A composite glyph binds its anchor through a component source dialog.
        studio.glyph_key.set("Aacute")
        studio.select_glyph()
        root.update()
        studio.anchor.set("top")
        with patch("glyphsplice.desktop.studio.simpledialog.askstring",
                   side_effect=["A", "body/p2"]):
            studio.bind_component_source()
        link = studio.draft.anchor_links["top"]
        assert (link.glyph, link.contour, link.node) == ("A", "body", "p2"), link
        studio.unbind_anchor()
        assert "top" not in studio.draft.anchor_links
        # Re-create the shipped binding for the remaining broken-source checks.
        studio.draft.anchor_links["top"] = link

        # Breaking the source produces an explicit, named failure in the issue list.
        studio.glyph_key.set("A")
        studio.select_glyph()
        root.update()
        light = studio.draft
        body_index = next(i for i, c in enumerate(light.contours) if c.key == "body")
        ring = light.contours[body_index]
        light.contours[body_index] = type(ring)(
            ring.key, tuple(n for n in ring.nodes if n.key != "p2"))
        studio.refresh_issues()
        anchor_issues = [i for i in studio.issues if i.code == "ANCHOR_LINK"]
        assert anchor_issues and "p2" in anchor_issues[0].detail
        color, reason = studio._link_state(light.anchor_links["top"])
        assert "p2" in reason and "body" in reason
        studio.draw_outline()
        root.update()

        # A neighbouring glyph without that binding still renders on the proof.
        studio.refresh_proof()
        v_placement = next(p for p in studio.proof.placements if p.key == "V")
        assert v_placement.shape is not None
        print("Tk linked-anchor interactions verified: follow, rotate, bind, unbind, broken source.")
    finally:
        root.destroy()


if __name__ == "__main__":
    main()
