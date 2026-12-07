"""Locate incompatible outlines and broken attachment graphs."""

from dataclasses import dataclass

from glyphsplice.design.project import Glyph, Master, Project


@dataclass(frozen=True)
class Issue:
    code: str
    glyph: str
    master: str | None
    item: str
    detail: str


def correspondence(glyph: Glyph, masters: tuple[str, str]) -> list[Issue]:
    first, last = (glyph.masters[label] for label in masters)
    issues = []

    def report(code, item, message):
        issues.append(Issue(code, glyph.key, None, item, message))

    if [c.key for c in first.contours] != [c.key for c in last.contours]:
        report("CONTOUR_ORDER", "", "Contour names or order differ between masters.")
    else:
        for a, b in zip(first.contours, last.contours):
            if [n.key for n in a.nodes] != [n.key for n in b.nodes]:
                report("NODE_ORDER", a.key, "Node names, count or start point differ.")
            a_area, b_area = a.signed_area(), b.signed_area()
            if a_area * b_area < 0:
                report("WINDING", a.key, "Contour winding changes between masters.")

    if first.anchors.keys() != last.anchors.keys():
        report("ANCHOR_SET", "", "Anchor names differ between masters.")
    if first.anchor_links.keys() != last.anchor_links.keys():
        report("ANCHOR_LINK_SET", "", "Anchor node bindings differ between masters.")
    else:
        for anchor_name, link in first.anchor_links.items():
            other = last.anchor_links[anchor_name]
            # Offsets legitimately differ per master; the referenced source must not.
            if (link.contour, link.node, link.glyph) != (other.contour, other.node, other.glyph):
                report("ANCHOR_LINK_SET", anchor_name,
                       f"Anchor {anchor_name} follows different nodes between masters.")
    if first.components != last.components:
        report("COMPONENT_ORDER", "", "Components, order or attachment references differ.")
    return issues


def _anchor_link_issues(project, glyph, draft, label, report):
    for anchor_name, link in draft.anchor_links.items():
        if link.glyph is not None:
            source_glyph = project.glyphs.get(link.glyph)
            if source_glyph is None:
                report("ANCHOR_LINK", anchor_name,
                       f"Anchor {anchor_name} is linked to missing glyph {link.glyph}.")
                continue
            source_draft = source_glyph.masters[label]
            where = f"{link.glyph}/"
        else:
            source_draft, where = draft, ""
        contour = next((ring for ring in source_draft.contours if ring.key == link.contour), None)
        if contour is None:
            report("ANCHOR_LINK", anchor_name,
                   f"Anchor {anchor_name} is linked to missing contour {where}{link.contour}.")
            continue
        if not any(node.key == link.node for node in contour.nodes):
            report("ANCHOR_LINK", anchor_name,
                   f"Anchor {anchor_name} is linked to missing node {link.node} "
                   f"on contour {where}{link.contour}.")


def local_issues(project: Project, glyph: Glyph, label: str) -> list[Issue]:
    draft = glyph.masters[label]
    issues = []

    def report(code, item, message):
        issues.append(Issue(code, glyph.key, label, item, message))

    for contour in draft.contours:
        if abs(contour.signed_area()) < 1e-6:
            report("ZERO_AREA", contour.key, "Contour has near-zero signed area.")
    _anchor_link_issues(project, glyph, draft, label, report)
    for component in draft.components:
        target = project.glyphs.get(component.glyph)
        if component.target not in draft.anchors:
            report("TARGET_ANCHOR", component.key, f"Owner has no {component.target} anchor.")
        if target is None:
            report("MISSING_COMPONENT", component.key, f"No glyph named {component.glyph}.")
        elif component.source not in target.masters[label].anchors:
            report("SOURCE_ANCHOR", component.key, f"{component.glyph} has no {component.source} anchor.")
    return issues


def cycles(project: Project, label: str) -> list[Issue]:
    issues = []
    active = set()
    complete = set()
    for key in project.glyphs:
        if key in complete:
            continue
        active.add(key)
        stack = [(key, iter(project.glyphs[key].masters[label].components))]
        while stack:
            owner, edges = stack[-1]
            edge = next(edges, None)
            if edge is None:
                active.remove(owner)
                complete.add(owner)
                stack.pop()
            elif edge.glyph in active:
                chain = " → ".join([item[0] for item in stack] + [edge.glyph])
                issues.append(Issue("COMPONENT_CYCLE", owner, label, edge.key, chain))
            elif edge.glyph in project.glyphs and edge.glyph not in complete:
                active.add(edge.glyph)
                stack.append((edge.glyph, iter(project.glyphs[edge.glyph].masters[label].components)))
    return issues


def inspect(project: Project) -> list[Issue]:
    issues = []
    for glyph in project.glyphs.values():
        issues.extend(correspondence(glyph, project.masters))
        for label in project.masters:
            issues.extend(local_issues(project, glyph, label))
    for label in project.masters:
        issues.extend(cycles(project, label))
    return issues
