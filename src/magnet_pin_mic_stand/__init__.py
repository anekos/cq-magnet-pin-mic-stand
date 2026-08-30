import math

import cadquery as cq
from click_cadquery import BuildParam, define_app
from click_cadquery.git import version_number as ver

# extrusion margin beyond each magnet hole, trimmed away by the desk/tip cuts
_MARGIN = 60.0
# half-size of the boolean cutter boxes used for the desk/tip cuts
_CUTTER_HALF = 1000.0


class Param(BuildParam):
    width: float = 20.0
    corner_fillet: float = 3.0
    tip_chamfer: float = 1.0
    length: float = 150.0
    angle: float = 60.0
    foot_length: float = 50.0
    magnet_hole_diameter: float = 15.1
    magnet_hole_depth: float = 3.0

    @property
    def filename(self) -> str:
        return f"v{ver()}-{self.width}w{self.length}l{self.angle}a.stl"


def build(param: Param) -> cq.Workplane:
    angle_rad = math.radians(param.angle)
    dir_x = math.cos(angle_rad)
    dir_z = math.sin(angle_rad)

    t_min = -_MARGIN
    t_max = param.length + _MARGIN
    span = t_max - t_min

    start = cq.Vector(dir_x * t_min, 0, dir_z * t_min)
    bar_plane = cq.Plane(origin=start, xDir=(0, 1, 0), normal=(dir_x, 0, dir_z))
    result = cq.Workplane(bar_plane).rect(param.width, param.width).extrude(span)

    long_edges = cq.selectors.ParallelDirSelector(cq.Vector(dir_x, 0, dir_z))
    result = result.edges(long_edges).fillet(param.corner_fillet)

    # cut flat where the bar meets the desk (Z=0 plane)
    bottom_cutter = cq.Workplane(
        obj=cq.Solid.makeBox(
            2 * _CUTTER_HALF,
            2 * _CUTTER_HALF,
            _CUTTER_HALF,
            pnt=cq.Vector(-_CUTTER_HALF, -_CUTTER_HALF, -_CUTTER_HALF),
        )
    )
    result = result.cut(bottom_cutter)

    # foot: an isosceles triangle gusset in the lean plane, symmetric about
    # the vertical line through its own base's midpoint, entirely ahead of
    # the base hole (nothing behind it). Its apex sits on the shaft's own
    # centerline, so it merges into the shaft with no gap.
    foot_apex_x = param.foot_length / 2
    foot_apex_z = foot_apex_x * math.tan(angle_rad)
    foot_plane = cq.Plane(
        origin=(0, param.width / 2, 0), xDir=(1, 0, 0), normal=(0, -1, 0)
    )
    foot = (
        cq.Workplane(foot_plane)
        .moveTo(0, 0)
        .lineTo(param.foot_length, 0)
        .lineTo(foot_apex_x, foot_apex_z)
        .close()
        .extrude(param.width)
    )

    # round the foot's two rising edges - where its front slope meets the
    # side faces, running from the desk up to the apex. These are the foot's
    # counterparts of the shaft's own long corner edges (also rising from
    # the desk, also rounded with corner_fillet), so they get the same
    # radius. Selected on the standalone prism by their direction (tip to
    # apex), where they are the only parallel pair.
    front_slant_dir = cq.Vector(foot_apex_x - param.foot_length, 0, foot_apex_z)
    foot = foot.edges(cq.selectors.ParallelDirSelector(front_slant_dir)).fillet(
        param.corner_fillet
    )

    result = result.union(foot)

    # cut flat at the tip, perpendicular to the desk (vertical face)
    tip_x = dir_x * param.length
    tip_z = dir_z * param.length
    tip_cutter = cq.Workplane(
        obj=cq.Solid.makeBox(
            _CUTTER_HALF,
            2 * _CUTTER_HALF,
            2 * _CUTTER_HALF,
            pnt=cq.Vector(tip_x, -_CUTTER_HALF, -_CUTTER_HALF),
        )
    )
    result = result.cut(tip_cutter)

    # the tip face's perimeter is a very oblique cut of the tilted bar, which
    # leaves a knife-sharp edge; a chamfer (not fillet - OCCT rejects any
    # fillet on this loop above ~0.3mm) takes the edge off it
    result = result.faces(">X").edges().chamfer(param.tip_chamfer)

    # base magnet hole: axis vertical, opening on the desk-facing bottom
    base_hole = (
        cq.Workplane(cq.Plane(origin=(0, 0, 0), xDir=(1, 0, 0), normal=(0, 0, 1)))
        .circle(param.magnet_hole_diameter / 2)
        .extrude(param.magnet_hole_depth)
    )
    result = result.cut(base_hole)

    # foot magnet hole: same as the base hole, centered under the foot
    foot_hole = (
        cq.Workplane(
            cq.Plane(origin=(foot_apex_x, 0, 0), xDir=(1, 0, 0), normal=(0, 0, 1))
        )
        .circle(param.magnet_hole_diameter / 2)
        .extrude(param.magnet_hole_depth)
    )
    result = result.cut(foot_hole)

    # tip magnet hole: axis horizontal, opening on the vertical tip face
    tip_hole = (
        cq.Workplane(
            cq.Plane(origin=(tip_x, 0, tip_z), xDir=(0, 1, 0), normal=(-1, 0, 0))
        )
        .circle(param.magnet_hole_diameter / 2)
        .extrude(param.magnet_hole_depth)
    )
    result = result.cut(tip_hole)

    return result


main = define_app(Param, build)
