"""
Builds six AusHFG planning units in the open Revit file, which may be empty: inpatient, operating,
emergency, intensive care, neonatal and maternity. Walls, doors, separation lines, rooms and ceilings.

Each unit goes on its own level, named after it: 100 m, 110 m and so on. A unit is laid out once; its
wall plan is worked out before anything is drawn, so no walls overlap, one wall type is used, rooms along
a corridor front it in one line, and separation lines are only drawn where there is no wall.

The sample rooms, door families, wall and ceiling types come from the standard components model. Set
SOURCE_MODEL to its path, or have it open in the same Revit session.

Run it from an IronPython shell inside Revit 2026. It needs duHast and nothing else. The result is saved
as a new file. Progress is printed and written to aushfg_units.log in your Documents folder.

Concept layouts, not reviewed designs.
"""

import io
import os
import sys
import time
import uuid

# ------------------------------------------- settings -------------------------------------------

# the standard components model. Not needed if it is open already, or is the file you run this in
SOURCE_MODEL = r""
# folder which contains the "duHast" folder. Leave empty if your shell can import duHast already
DUHAST_SRC = r""
# save the result as a new file
SAVE_RESULT = True
# the one wall type
WALL_TYPE = "Generic 90 Frame WITH LINING BOTHSIDES"
# level of the sample rooms in the standard components model
SOURCE_LEVEL = "RL=0"
# room property which holds the room code, besides the room number
CODE_PARAMETER = "drofus_template_code"
FIRST_UNIT_ELEVATION = 100.0  # metres
UNIT_LEVEL_STEP = 10.0
PROGRESS_LOG = os.path.join(os.environ.get("USERPROFILE", ""), "Documents", "aushfg_units.log")

if DUHAST_SRC and DUHAST_SRC not in sys.path:
    sys.path.append(DUHAST_SRC)

import clr

clr.AddReference("RevitAPI")
clr.AddReference("System")

from System import Guid
from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    BuiltInCategory,
    BuiltInParameter,
    CategorySet,
    Ceiling,
    CeilingType,
    CopyPasteOptions,
    CurveArray,
    CurveElement,
    CurveLoop,
    DuplicateTypeAction,
    Element,
    ElementId,
    ElementTransformUtils,
    ExternalDefinitionCreationOptions,
    FailureProcessingResult,
    FailureResolutionType,
    FailureSeverity,
    FamilySymbol,
    FilteredElementCollector,
    IDuplicateTypeNamesHandler,
    IFailuresPreprocessor,
    Level,
    Line,
    SaveAsOptions,
    SharedParameterElement,
    SketchPlane,
    SpatialElementBoundaryOptions,
    SpecTypeId,
    Transaction,
    TransactionStatus,
    Transform,
    UV,
    ViewFamily,
    ViewFamilyType,
    ViewPlan,
    Wall,
    WallType,
    XYZ,
)
from Autodesk.Revit.DB.Structure import StructuralType

from duHast.Utilities.Objects.result import Result
from duHast.Revit.Common.transaction import in_transaction
from duHast.Revit.Levels.levels import get_levels_in_model
from duHast.Revit.Rooms.rooms import get_all_rooms

MM = 1.0 / 304.8  # millimetres to Revit's internal feet


# ------------------------------------------- progress -------------------------------------------

STARTED = [time.time()]


def progress(message):
    line = u"{} (+{:.0f}s) {}".format(
        time.strftime("%H:%M:%S"), time.time() - STARTED[0], message
    )
    print(line)
    if PROGRESS_LOG:
        try:
            with io.open(PROGRESS_LOG, "a", encoding="utf-8") as log:
                log.write(line + u"\n")
        except (IOError, OSError):
            pass


# ------------------------------------------- failures -------------------------------------------


class HandleFailures(IFailuresPreprocessor):
    """
    Dismisses warnings. Where Revit can fix an error by detaching or unlocking, which removes
    nothing, it does. Any other error rolls the transaction back.
    """

    def __init__(self):
        self.errors = []
        self.fixed = []
        self.passes = 0

    def PreprocessFailures(self, accessor):
        try:
            return self._handle(accessor)
        except Exception as e:
            # an exception escaping here makes Revit roll back without a word
            self.errors.append(u"failure handling: {}".format(e))
            return FailureProcessingResult.ProceedWithRollBack

    def _handle(self, accessor):
        # Revit asks again after each fix: the limit only stops a fix which does not take from looping
        self.passes += 1
        resolved = False
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == FailureSeverity.Warning:
                accessor.DeleteWarning(failure)
                continue
            text = failure.GetDescriptionText()
            for kind in [
                FailureResolutionType.DetachElements,
                FailureResolutionType.UnlockConstraints,
            ]:
                if failure.HasResolutionOfType(kind) and self.passes <= 50:
                    failure.SetCurrentResolutionType(kind)
                    accessor.ResolveFailure(failure)
                    self.fixed.append(text)
                    resolved = True
                    break
            else:
                self.errors.append(text)
        if self.errors:
            return FailureProcessingResult.ProceedWithRollBack
        if resolved:
            return FailureProcessingResult.ProceedWithCommit
        return FailureProcessingResult.Continue


def in_one_step(doc, name, action):
    transaction = Transaction(doc, name)
    failures = HandleFailures()
    options = transaction.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(failures)
    options.SetClearAfterRollback(True)
    transaction.SetFailureHandlingOptions(options)
    result = in_transaction(transaction, action)
    if result.status and transaction.GetStatus() != TransactionStatus.Committed:
        result.update_sep(False, "Revit rolled the transaction back")
    if failures.errors:
        result.update_sep(False, "; ".join(sorted(set(failures.errors))))
    for text in sorted(set(failures.fixed)):
        progress(
            u"{}: Revit detached or unlocked to fix {} x: {}".format(name, failures.fixed.count(text), text)
        )
    return result


# ------------------------------------------- geometry -------------------------------------------
# Plain numbers, millimetres, no Revit: the wall plan of a unit is worked out before anything is drawn.
#
# A component is a sample room, relative to its room point:
#   {"name", "area" (m2), "loop": [(x0, y0, x1, y1, kind)], "walls": [(x0, y0, x1, y1, width, type name)],
#    "doors": [{"at", "symbol", "facing", "hand"}]}
# kind is "w" (bounded by a wall), "sep" (by a separation line) or "none".

WALL = 110.0  # width of the one wall type used
SNAP = 150.0  # lines closer than this are the same line
NOT_WALLS = ("LAMINATE PANEL", "BULKHEAD")
DOWN, UP = 0, 180  # which way a room's entry faces

# rooms put together from samples. "slots": rooms inside walls the host already brings.
# "attach": rooms added beside the host as (code, turn, side), from the front backwards on each side.
# "turn" turns the host first; "at door" puts the added room where the host has a door on that side.
# "mirror": side by side, every second one is mirrored, so that two chamfered ensuites are back to back.
# "stack": side by side, two share a column with their ensuites one behind the other, the front one
# belonging to one room and the rear one to its mirrored neighbour
MODULES = {
    "single": {"host": "1BR-ST-A1", "mirror": True,
               "extra": [(-75, -3860, 1950, -3860), (-75, -3860, -75, -3540), (1950, -3860, 1950, -3540)],
               "slots": [("ENS-ST-A1", (955, -2170))]},
    "single accessible": {"host": "1BR-BA", "host_code": "1BR-ST-A1", "attach": [("ENS-ACC", -90, "left")]},
    "bariatric": {"host": "1BR-BA", "attach": [("ENS-BA", 0, "left")]},
    "isolation": {"host": "1BR-IS-N1", "attach": [("ANRM", 0, "left"), ("ENS-ST-C", 180, "left")]},
    "two bed": {"host": "2BR-ST-A1", "mirror": True, "extra": [(-75, -5015, 1950, -5015)],
                "slots": [("ENS-ST-A1", (1005, -3795))]},
    "four bed": {"host": "4BR-ST", "extra": [],
                 "slots": [("ENS-ST-A1", (-2900, -3300)), ("ENS-ST-A1", (2900, -3300))]},
    # rooms with an ensuite of their own, whose only door opens into the room
    "assessment": {"stack": True, "host": "1BR-H-12", "attach": [("ENS-ST-C", 180, "left")]},
    "birth": {"stack": True, "host": "BIRM-A", "turn": 90, "at door": True, "attach": [("ENS-BR", 90, "right")]},
    "isolation bay": {"stack": True, "host": "PBTR-AS", "attach": [("ENS-ST-C", 180, "left")]},
    "isolation bay with anteroom": {"host": "PBTR-AS",
                                    "attach": [("ANRM", 0, "left"), ("ENS-ST-C", 0, "right")]},
    "icu single": {"stack": True, "host": "1BR-IC", "attach": [("ENS-ACC", -90, "left")]},
    "icu single after anteroom": {"host": "1BR-IC", "attach": [("ENS-ACC", 90, "right")]},
}


def turn(angle, x, y):
    """Rotates about the origin by quarter turns."""

    angle = angle % 360
    if angle == 90:
        return -y, x
    if angle == 180:
        return -x, -y
    if angle == 270:
        return y, -x
    return x, y


def turn_segment(angle, s, dx=0.0, dy=0.0):
    x0, y0 = turn(angle, s[0], s[1])
    x1, y1 = turn(angle, s[2], s[3])
    return (x0 + dx, y0 + dy, x1 + dx, y1 + dy)


def bounds(segments):
    xs = [s[0] for s in segments] + [s[2] for s in segments]
    ys = [s[1] for s in segments] + [s[3] for s in segments]
    return min(xs), min(ys), max(xs), max(ys)


def line_of(s):
    """A segment as (direction, offset, from, to): the direction has x > 0, or is straight up."""

    dx, dy = s[2] - s[0], s[3] - s[1]
    length = (dx * dx + dy * dy) ** 0.5
    ux, uy = dx / length, dy / length
    if abs(ux) <= 2e-3:
        ux, uy = 0.0, 1.0
    elif abs(uy) <= 2e-3:
        ux, uy = 1.0, 0.0
    elif ux < 0:
        ux, uy = -ux, -uy
    a = s[0] * ux + s[1] * uy
    b = s[2] * ux + s[3] * uy
    offset = -(s[0] + s[2]) / 2.0 * uy + (s[1] + s[3]) / 2.0 * ux
    return (ux, uy), offset, min(a, b), max(a, b)


def parallel(a, b):
    return abs(a[0] * b[1] - a[1] * b[0]) < 0.02


def is_square(s):
    """Runs along X or Y."""

    return abs(s[2] - s[0]) < 5 or abs(s[3] - s[1]) < 5


def distinct(segments):
    """Angled segments, each once. They are kept as the sample has them."""

    found = {}
    for s in segments:
        key = tuple(sorted([(round(s[0] / 50.0), round(s[1] / 50.0)), (round(s[2] / 50.0), round(s[3] / 50.0))]))
        found.setdefault(key, s)
    return list(found.values())


def segment_of(direction, offset, low, high):
    ux, uy = direction
    return (low * ux - offset * uy, low * uy + offset * ux, high * ux - offset * uy, high * uy + offset * ux)


def union(intervals, gap=1.0):
    result = []
    for low, high in sorted(intervals):
        if result and low <= result[-1][1] + gap:
            result[-1][1] = max(result[-1][1], high)
        else:
            result.append([low, high])
    return result


def subtract(low, high, holes):
    parts, at = [], low
    for a, b in union(holes):
        if b <= at or a >= high:
            continue
        if a > at:
            parts.append((at, a))
        at = max(at, b)
    if at < high:
        parts.append((at, high))
    return parts


def clip(s, box):
    """The part of a segment inside a box, or None."""

    start, end = 0.0, 1.0
    for axis in (0, 1):
        p, q = s[axis], s[axis + 2]
        low, high = box[axis], box[axis + 2]
        if abs(q - p) < 1e-6:
            if p < low or p > high:
                return None
            continue
        t0, t1 = sorted([(low - p) / float(q - p), (high - p) / float(q - p)])
        start, end = max(start, t0), min(end, t1)
    if end <= start:
        return None
    dx, dy = s[2] - s[0], s[3] - s[1]
    return (s[0] + dx * start, s[1] + dy * start, s[0] + dx * end, s[1] + dy * end)


def covered(edge, walls, reach=250.0):
    """The intervals of an edge, along its own line, which have a wall on or right beside them."""

    direction, offset, low, high = line_of(edge)
    parts = []
    for wall in walls:
        d, o, a, b = line_of(wall)
        if parallel(d, direction) and abs(o - offset) <= reach and b > low and a < high:
            parts.append((a, b))
    return parts


def room_shape(component, extra=(), below=None, own_walls_only=True):
    """
    The wall centre lines and openings of one sample room, in its own coordinates.

    :return: (walls, separation lines, box)
    """

    loop = [tuple(e) for e in component["loop"]]
    x0, y0, x1, y1 = bounds(loop)
    sides = [x0, y0, x1, y1]
    box = [x0, y0, x1, y1]
    for index, sign in enumerate((-1, -1, 1, 1)):
        axis = index % 2
        along = [e for e in loop
                 if abs(e[axis] - sides[index]) < 5 and abs(e[axis + 2] - sides[index]) < 5]
        if any(e[4] != "sep" for e in along) or not along:
            box[index] += sign * WALL / 2
    if below is not None:
        box[1] = min(box[1], below)

    walls = []
    reach = (box[0] - 70, box[1] - 70, box[2] + 70, box[3] + 70)
    for wall in component["walls"]:
        s, width, name = tuple(wall[:4]), wall[4], wall[5]
        if name.startswith(NOT_WALLS):
            continue
        if abs(width - WALL) > 1:
            # a thicker or thinner wall: move the line so that the face towards the room stays put
            direction, offset, low, high = line_of(s)
            own = 0.0  # the room point, where the sample is measured from
            offset += (own - offset) / abs(own - offset or 1) * (width - WALL) / 2
            s = segment_of(direction, offset, low, high)
        piece = clip(s, reach)
        if piece is not None and own_walls_only and not any(covered(e[:4], [piece], 250) for e in loop):
            continue  # a divider inside the room, which does not bound it
        if piece is not None and line_of(piece)[3] - line_of(piece)[2] > 150:
            walls.append(piece)
    walls.extend(tuple(s) for s in extra)

    # an edge which the sample bounds with a wall but which has none here still gets one
    middle = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
    for e in loop:
        if e[4] != "w":
            continue
        direction, offset, low, high = line_of(e[:4])
        if high - low < 150:
            continue
        have = covered(e[:4], walls, 200)
        missing = [(a, b) for a, b in subtract(low, high, have) if b - a > 300]
        if missing:
            centre = -middle[0] * direction[1] + middle[1] * direction[0]
            offset += -WALL / 2 if centre > offset else WALL / 2
            for a, b in missing:
                walls.append(segment_of(direction, offset, a - WALL / 2, b + WALL / 2))

    openings = []
    for e in loop:
        if e[4] != "sep":
            continue
        direction, offset, low, high = line_of(e[:4])
        have = covered(e[:4], walls)
        if not have and abs(e[0] - e[2]) < 5:
            # the open side of a bay: a neighbour's wall built on this line must not eat into the room
            for index, sign in ((0, -1), (2, 1)):
                if abs(e[0] - sides[index]) < 5:
                    offset = -(e[0] + sign * WALL / 2)
                    box[index] = e[0] + sign * WALL / 2
        for a, b in subtract(low, high, have):
            if b - a > 150:
                openings.append(segment_of(direction, offset, a, b))
    return walls, openings, tuple(box)


def door_side_turn(component, box):
    """The turn which brings a room's entry to the bottom. Rooms without a door stay as they are."""

    reach = 500.0
    sides = {0: 0, 270: 0, 180: 0, 90: 0}
    for door in component["doors"]:
        x, y = door["at"]
        near = [(d, angle) for d, angle in [
            (abs(y - box[1]), 0), (abs(x - box[2]), 270), (abs(y - box[3]), 180), (abs(x - box[0]), 90)
        ] if d < reach]
        if near:
            sides[min(near)[1]] += 1
    if sides[0] or not any(sides.values()):
        return 0
    return max(sides, key=sides.get)


def turned_door(door, angle, dx=0.0, dy=0.0):
    x, y = turn(angle, *door["at"])
    return {"at": (x + dx, y + dy), "symbol": door["symbol"], "width": door.get("width", 1000.0),
            "facing": turn(angle, *door["facing"]), "hand": turn(angle, *door["hand"])}


def mirrored(shape, about=0.0):
    """A module shape mirrored left to right, about the line x = about."""

    def x(value):
        return 2.0 * about - value

    def segments(found):
        return [(x(s[0]), s[1], x(s[2]), s[3]) for s in found]

    doors = [dict(d, at=(x(d["at"][0]), d["at"][1]), facing=(-d["facing"][0], d["facing"][1]),
                  hand=(-d["hand"][0], d["hand"][1])) for d in shape["doors"]]
    box = shape["box"]
    return {"walls": segments(shape["walls"]), "openings": segments(shape["openings"]), "doors": doors,
            "rooms": [(c, n, x(px), py, f) for c, n, px, py, f in shape["rooms"]],
            "box": (x(box[2]), box[1], x(box[0]), box[3])}


def joined(shapes):
    return {"walls": [s for p in shapes for s in p["walls"]],
            "openings": [s for p in shapes for s in p["openings"]],
            "doors": [d for p in shapes for d in p["doors"]],
            "rooms": [r for p in shapes for r in p["rooms"]],
            "box": bounds([p["box"] for p in shapes])}


def module_shape(name, components, stacked=False):
    """
    Walls, separation lines, doors and rooms of a module, its entry at the bottom.

    :return: dict with "walls", "openings", "doors", "rooms" [(sample code, room code, x, y)], "box"
    """

    module = MODULES.get(name, {"host": name})
    host = components[module["host"]]
    extra = module.get("extra", ())
    below = None
    if module.get("slots"):
        ys = [s[1] for s in extra] + [s[3] for s in extra]
        below = min(ys) if ys else -4505.0
    walls, openings, box = room_shape(host, extra, below, not module.get("slots"))
    doors = [turned_door(d, 0) for d in host["doors"]]
    rooms = [(module["host"], module.get("host_code", module["host"]), 0.0, 0.0, False)]
    for code, point in module.get("slots", []):
        rooms.append((code, code, point[0], point[1], True))  # fitted into the host

    boxes = [box]
    if not module.get("slots"):
        angle = module.get("turn", door_side_turn(host, box))
        if angle:
            walls = [turn_segment(angle, s) for s in walls]
            openings = [turn_segment(angle, s) for s in openings]
            doors = [turned_door(d, angle) for d in doors]
            rooms = [(c, n) + turn(angle, x, y) + (f,) for c, n, x, y, f in rooms]
            box = bounds([turn_segment(angle, box)])
            boxes = [box]
    if module.get("attach"):
        left, front, right = box[0], box[1], box[2]
        host_doors = doors
        doors = [d for d in doors if abs(d["at"][1] - front) < 300]  # the way in from the corridor
        at = {"left": front, "right": front}
        host_part = (len(walls), len(openings), len(doors), len(rooms))
        for code, angle, side in module["attach"]:
            other = components[code]
            other_walls, other_openings, other_box = room_shape(other)
            low_x, low_y, high_x, high_y = bounds([turn_segment(angle, other_box)])
            dx = left - high_x if side == "left" else right - low_x
            dy = at[side] - low_y
            if module.get("at door") and not stacked:
                edge = left if side == "left" else right
                ours = [d for d in host_doors if abs(d["at"][0] - edge) < 300]
                theirs = [turned_door(d, angle) for d in other["doors"]]
                if ours and theirs:
                    dy = ours[0]["at"][1] - theirs[0]["at"][1]
            walls += [turn_segment(angle, s, dx, dy) for s in other_walls]
            openings += [turn_segment(angle, s, dx, dy) for s in other_openings]
            doors += [turned_door(d, angle, dx, dy) for d in other["doors"]]
            rooms.append((code, code, turn(angle, 0, 0)[0] + dx, turn(angle, 0, 0)[1] + dy, False))
            boxes.append((low_x + dx, low_y + dy, high_x + dx, high_y + dy))
            at[side] = high_y + dy
    shape = {"walls": walls, "openings": openings, "doors": doors, "rooms": rooms, "box": bounds(boxes)}
    if not stacked:
        return shape
    # this room and its mirror image, either side of one column which holds both ensuites
    low_x, low_y, high_x, high_y = boxes[1]
    w, o, d, r = host_part
    depth = high_y - low_y
    rear = {"walls": [(a, b + depth, c, e + depth) for a, b, c, e in walls[w:]],
            "openings": [(a, b + depth, c, e + depth) for a, b, c, e in openings[o:]],
            "doors": [turned_door(door, 0, 0.0, depth) for door in doors[d:]],
            "rooms": [(c, n, x, y + depth, f) for c, n, x, y, f in rooms[r:]],
            "box": (low_x, low_y + depth, high_x, high_y + depth)}
    other = mirrored(shape, (low_x + high_x) / 2.0)
    host = dict(shape, walls=walls[:w], openings=openings[:o], doors=doors[:d], rooms=rooms[:r], box=boxes[0])
    return joined([other, host, rear])


class Placer(object):
    """Puts modules side by side, sharing their side walls, with their entries on one line."""

    def __init__(self, components):
        self.components = components
        self.placed = []  # module shapes where they go
        self.zone = None  # name of the zone being placed

    def _items(self, items, face):
        for item in items:
            name, quantity = item if isinstance(item, tuple) else (item, 1)
            module = MODULES.get(name, {})
            shapes = []
            if module.get("stack") and quantity > 1:
                shapes += [module_shape(name, self.components, True)] * (quantity // 2)
                quantity %= 2
            shape = module_shape(name, self.components)
            for number in range(quantity):
                # turning a row to face the other way also reverses which one comes first
                flip = module.get("mirror") and (number % 2 == 1) != (face == UP)
                shapes.append(mirrored(shape) if flip else shape)
            for shape in shapes:
                yield shape, bounds([turn_segment(face, shape["box"])])

    def size(self, items, face):
        parts = list(self._items(items, face))
        width = sum(b[2] - b[0] for _, b in parts) / 1000.0
        depth = max(b[3] - b[1] for _, b in parts) / 1000.0
        return width, depth

    def row(self, x, y, items, face):
        width, depth = self.size(items, face)
        at = x * 1000.0
        for shape, box in self._items(items, face):
            # entries in line: at the bottom of the row if they face down, else at its top
            lift = 0.0 if face == DOWN else depth * 1000.0 - (box[3] - box[1])
            dx, dy = at - box[0], y * 1000.0 + lift - box[1]
            self.placed.append({
                "zone": self.zone,
                "walls": [turn_segment(face, s, dx, dy) for s in shape["walls"]],
                "openings": [turn_segment(face, s, dx, dy) for s in shape["openings"]],
                "doors": [turned_door(d, face, dx, dy) for d in shape["doors"]],
                "rooms": [(c, n, turn(face, px, py)[0] + dx, turn(face, px, py)[1] + dy, f)
                          for c, n, px, py, f in shape["rooms"]],
            })
            at += box[2] - box[0]
        return width, depth


class Codes(object):
    """Stands in for the placer on a first pass, to learn which sample rooms a plan needs."""

    def __init__(self):
        self.codes = set()

    def size(self, items, face):
        for item in items:
            name = item[0] if isinstance(item, tuple) else item
            module = MODULES.get(name, {"host": name})
            self.codes.add(module["host"])
            self.codes.update(a[0] for a in module.get("attach", []))
            self.codes.update(s[0] for s in module.get("slots", []))
        return 1.0, 1.0

    def row(self, x, y, items, face):
        return self.size(items, face)


def merge(segments):
    """Segments on the same line, or nearly, as one set of lines which do not overlap."""

    lines = sorted((line_of(s) for s in segments), key=lambda l: l[3] - l[2], reverse=True)
    merged = {}  # direction -> [offset, intervals]
    for direction, offset, low, high in lines:
        for line in merged.setdefault(direction, []):
            if abs(line[0] - offset) < SNAP and any(a <= high + SNAP and low <= b + SNAP for a, b in line[1]):
                line[1].append((low, high))
                break
        else:
            merged[direction].append([offset, [(low, high)]])
    # two lines may only have come to touch through a third
    for direction, group in merged.items():
        group.sort()
        index = 0
        while index + 1 < len(group):
            a, b = group[index], group[index + 1]
            if b[0] - a[0] < WALL + 5 and any(c < f and e < d for c, d in a[1] for e, f in b[1]):
                a[1].extend(b[1])
                del group[index + 1]
            else:
                index += 1
    return merged


def snap_ends(lines, targets):
    """Ends which stop just short of, or just past, a crossing line are moved onto it."""

    result = {}
    for direction, group in lines.items():
        axis = 0 if direction[0] else 1
        result[direction] = []
        for offset, intervals in group:
            moved = []
            for interval in intervals:
                ends = list(interval)
                for index in (0, 1):
                    best = None
                    for other, others in targets.items():
                        if other == direction:
                            continue
                        for o, spans in others:
                            # a square line crossing: its offset is a position along this one
                            position = -o if other[1] else o
                            here = offset if axis == 0 else -offset
                            move = position - ends[index]
                            if abs(move) < SNAP and any(a - SNAP < here < b + SNAP for a, b in spans):
                                if best is None or abs(move) < abs(best):
                                    best = move
                    if best is not None:
                        ends[index] += best
                if ends[1] - ends[0] > 1:
                    moved.append((ends[0], ends[1]))
            result[direction].append([offset, union(moved)])
    return result


def together(a, b):
    """Two sets of lines as one, to snap to."""

    return dict((d, a.get(d, []) + b.get(d, [])) for d in set(a) | set(b))


def gap_to(point, s):
    """The nearest point of a segment to a point, and how far it is."""

    dx, dy = s[2] - s[0], s[3] - s[1]
    t = max(0.0, min(1.0, ((point[0] - s[0]) * dx + (point[1] - s[1]) * dy) / float(dx * dx + dy * dy)))
    x, y = s[0] + dx * t, s[1] + dy * t
    return ((point[0] - x) ** 2 + (point[1] - y) ** 2) ** 0.5, (x, y)


def closing(openings, walls):
    """Short separation lines where one stops just short of what it should meet."""

    added = []
    for index, s in enumerate(openings):
        for point in ((s[0], s[1]), (s[2], s[3])):
            others = walls + openings[:index] + openings[index + 1:] + added
            near = min([gap_to(point, o) for o in others] or [(1e9, None)])
            if near[0] <= 5:
                continue
            if near[0] < 200:
                added.append((point[0], point[1], near[1][0], near[1][1]))
    return [a for a in added if ((a[2] - a[0]) ** 2 + (a[3] - a[1]) ** 2) ** 0.5 > 5]


def clear_of_junctions(at, width, host, walls):
    """A door is moved along its wall until no other wall runs into its opening."""

    direction, offset, low, high = line_of(walls[host])
    ux, uy = direction
    along = at[0] * ux + at[1] * uy
    need = width / 2.0 + WALL / 2 + 40  # from the door's middle to the middle of the other wall
    meeting = []
    for index, s in enumerate(walls):
        other, o, a, b = line_of(s)
        if index == host or parallel(other, direction):
            continue
        for end in ((s[0], s[1]), (s[2], s[3])):
            if gap_to(end, walls[host])[0] < 5:
                meeting.append(end[0] * ux + end[1] * uy)
    if all(abs(along - m) >= need - 1 for m in meeting):
        return at
    spots = [m + side * need for m in meeting for side in (-1, 1)]
    free = [p for p in spots
            if low + width / 2.0 + 50 <= p <= high - width / 2.0 - 50
            and all(abs(p - m) >= need - 1 for m in meeting)]
    if not free:
        return at
    best = min(free, key=lambda p: abs(p - along))
    if abs(best - along) > 900:
        return at
    return (at[0] + ux * (best - along), at[1] + uy * (best - along))


def wall_plan(placed):
    """
    The walls, separation lines, doors and rooms of a whole unit. No two walls overlap, and no
    separation line runs along a wall.
    """

    every_wall = [s for m in placed for s in m["walls"]]
    every_opening = [s for m in placed for s in m["openings"]]
    walls = merge([s for s in every_wall if is_square(s)])
    openings = merge([s for s in every_opening if is_square(s)])
    walls = snap_ends(walls, walls)
    openings = snap_ends(openings, together(openings, walls))
    walls = snap_ends(walls, together(walls, openings))

    wall_segments, opening_segments = [], []
    for direction, group in walls.items():
        for offset, intervals in group:
            wall_segments += [segment_of(direction, offset, a, b) for a, b in union(intervals) if b - a > 20]
    for direction, group in openings.items():
        for offset, intervals in group:
            built = [(a, b) for o, spans in walls.get(direction, []) if abs(o - offset) < SNAP
                     for a, b in spans]
            for low, high in union(intervals):
                for a, b in subtract(low, high, built):
                    if b - a > 20:
                        opening_segments.append(segment_of(direction, offset, a, b))
    wall_segments += distinct([s for s in every_wall if not is_square(s)])
    opening_segments += distinct([s for s in every_opening if not is_square(s)])

    opening_segments += closing(opening_segments, wall_segments)

    doors, clashes = [], 0
    for door in [d for m in placed for d in m["doors"]]:
        x, y = door["at"]
        fx, fy = door["facing"]
        best = None
        for index, s in enumerate(wall_segments):
            direction, offset, low, high = line_of(s)
            ux, uy = direction
            if abs(ux * fx + uy * fy) > 0.15:
                continue
            gap = offset - (-x * uy + y * ux)
            along = x * ux + y * uy
            if abs(gap) < 250 and low - 50 < along < high + 50 and (best is None or abs(gap) < best[0]):
                best = (abs(gap), index, (x - gap * uy, y + gap * ux))
        if best is None:
            clashes += 1
            continue
        at = best[2]
        if any(((at[0] - d["at"][0]) ** 2 + (at[1] - d["at"][1]) ** 2) ** 0.5 < 900 for d in doors):
            clashes += 1
            continue
        at = clear_of_junctions(at, door.get("width", 1000.0), best[1], wall_segments)
        doors.append({"at": at, "wall": best[1], "symbol": door["symbol"], "width": door.get("width", 1000.0),
                      "facing": door["facing"], "hand": door["hand"]})
    return {"walls": wall_segments, "openings": opening_segments, "doors": doors,
            "rooms": [r for m in placed for r in m["rooms"]], "doors_left_out": clashes}


# ------------------------------------------- the layouts ----------------------------------------

ZONE_CORRIDOR = 2.4  # metres, centre line to centre line
INSIDE = 1.5  # between rows of one zone
CLEAN_CORRIDOR = 1.5
THEATRE = "ORGN (PP-STH)"


def block(put, x, y, rows):
    """
    A zone: rows of rooms stacked from (x, y) upwards.

    :param rows: list of (items, face) or (items, face, extra space below), bottom row first
    :return: the zone's (width, depth)
    """

    width, at = 0.0, y
    for row in rows:
        items, face = row[0], row[1]
        at += row[2] if len(row) > 2 else 0.0  # extra space below this row, metres
        row_width, depth = put.row(x, at, items, face)
        width = max(width, row_width)
        at += depth + INSIDE
    depth = at - INSIDE - y
    return width, depth


def widest(put, *zones):
    return max(put.size(items, face)[0] for rows in zones for items, face in [r[:2] for r in rows])


def column(put, x, zones):
    """Zones above one another. Returns the x of the next column."""

    y = 0.0
    for name, rows in zones:
        put.zone = name
        depth = block(put, x, y, rows)[1]
        y += depth + ZONE_CORRIDOR
    return x + widest(put, *[rows for _, rows in zones]) + ZONE_CORRIDOR

def plan_inpatient(put):
    """A loop: bedrooms along two outer sides, support rooms in two rows in the middle."""

    beds_top = ["isolation", ("single", 7), ("two bed", 3), "bariatric"]
    beds_bottom = ["single accessible", ("single", 6), ("two bed", 3), "four bed"]
    core_top = ["LNPF-20", "INTV", "WCPU", "BHWS-B", "BBEV-OP", "BLIN", "SSTN-14", "OFF-CLN", "STPS-8",
                "MED-14", "CLN-10", "BRES", "BMEQ", "BHWS-B", "DTUR-14", "STEQ-20"]
    core_bottom = ["MEET-L-20", "OFF-S9", "SRM-15", "BPROP", "WCAC", "BHWS-B", "BLIN", "CLRM-5", "STGN",
                   "BMEQ", "BHWS-B", "DISP-10", "DTUR-10"]
    rows = [(beds_bottom, UP), (core_bottom, DOWN), (core_top, UP), (beds_top, DOWN)]
    sizes = [put.size(items, face) for items, face in rows]
    width = max(w for w, _ in sizes)
    y = 0.0
    zones = ["Patient bedrooms", "Staff and support", "Clinical support", "Patient bedrooms"]
    for number, ((items, face), (row_width, depth)) in enumerate(zip(rows, sizes)):
        put.zone = zones[number]
        indent = 0.0 if number in (0, 3) else (width - row_width) / 2.0
        put.row(indent, y, items, face)
        y += depth
        if number in (0, 2):
            y += 2.4  # the corridor


def plan_operating(put):
    """
    Places every room. put.row(x, y, items, face) lays rooms side by side from (x, y), metres, and
    returns (width, depth). An item is a code, or (code, quantity).
    """

    # ---- theatre block: two rows of theatres, sterile core between them
    staff_depth = put.size([("SRM-35", 1), "CHST-35", "MEET-L-55"], DOWN)[1]
    support = [("STEQ-20", 4), ("STGN", 4), "CLRM-10", "DISP-10", "BPATH", "AHBBF", ("BMEQ", 2)]
    support_depth = put.size(support, DOWN)[1]

    left_width = 19.5
    x0 = left_width + ZONE_CORRIDOR  # theatre block
    y_staff = 0.0
    y_support = y_staff + staff_depth + ZONE_CORRIDOR
    y_theatres = y_support + support_depth + ZONE_CORRIDOR

    theatre_width, theatre_depth = put.size([THEATRE], DOWN)
    column = max(put.size(["CLUP-10"], DOWN)[0], put.size(["SCRB-4"], DOWN)[0])

    def theatre_row(y, face):
        x = x0
        for pair in range(2):
            x += put.row(x, y, [THEATRE], face)[0]
            # scrub bays at the entry side, clean-up room at the core side, opening to the core
            scrub_depth = put.size(["SCRB-4"], face)[1]
            clean_depth = put.size(["CLUP-10"], face)[1]
            if face == DOWN:
                put.row(x, y, ["SCRB-4"], DOWN)
                put.row(x, y + scrub_depth, ["SCRB-4"], DOWN)
                put.row(x, y + theatre_depth - clean_depth, ["CLUP-10"], UP)
            else:
                put.row(x, y, ["CLUP-10"], DOWN)
                put.row(x, y + theatre_depth - scrub_depth, ["SCRB-4"], UP)
                put.row(x, y + theatre_depth - 2 * scrub_depth, ["SCRB-4"], UP)
            x += column
            x += put.row(x, y, [THEATRE], face)[0]
            if pair == 0:
                x += ZONE_CORRIDOR
        return x - x0

    put.zone = "Operating theatres"
    block_width = theatre_row(y_theatres, DOWN)

    core = [("BMEQ", 1), ("BLIN", 2), ("BBW", 2), ("STSS-20", 8), ("BLIN", 2), ("BMEQ", 1)]
    core_width, core_depth = put.size(core, DOWN)
    y_core = y_theatres + theatre_depth + CLEAN_CORRIDOR
    put.zone = "Sterile core"
    put.row(x0 + (block_width - core_width) / 2.0, y_core, core, DOWN)
    put.zone = "Operating theatres"
    y_upper = y_core + core_depth + CLEAN_CORRIDOR
    theatre_row(y_upper, UP)
    top = y_upper + theatre_depth


    # ---- clinical support below the theatres, staff below that
    put.zone = "Clinical support"
    width = put.row(x0, y_support, support, UP)[0]
    staff = [("SRM-35", 1), "CHST-35", "MEET-L-55", "MEET-12", "OFF-S12", "OFF-S9"]
    put.zone = "Staff"
    width, depth = put.row(x0, y_staff, staff, UP)

    # ---- entry and preoperative holding, left of the theatres
    hold_depth = put.size(["PBTR-H-9"], DOWN)[1]
    y = y_theatres
    put.zone = "Preoperative holding"
    put.row(0.0, y, [("PBTR-H-9", 4)], UP)
    station = ["SSTN-10", "BHWS-B", "BHWS-B", "BLIN", "BBW"]
    station_depth = put.size(station, DOWN)[1]
    put.row(0.0, y + hold_depth + 1.2, station, DOWN)
    y_second = y + hold_depth + station_depth + 2.4
    put.row(0.0, y_second, [("PBTR-H-9", 4)], DOWN)
    holding_top = y_second + hold_depth

    y = holding_top + ZONE_CORRIDOR
    put.zone = "Entry and changing"
    changing = ["INTV", ("CHPT", 3), "WCPT", "WCAC", "SHPT"]
    width, depth = put.row(0.0, y, changing, UP)
    y_entry = y + depth + ZONE_CORRIDOR
    entry = ["WAIT-30", "RECL-15", "OFF-CLN", ("WCAC", 2), "WCPU", "WCPU"]
    width, depth = put.row(0.0, y_entry, entry, DOWN)

    # ---- recovery, right of the theatres: two rows of bays facing each other across the staff base
    # clear of both the theatre block and the support row below it
    x = x0 + max(block_width, put.size(support, UP)[0]) + ZONE_CORRIDOR
    bay_depth = put.size(["PBTR-RS1"], DOWN)[1]
    y = y_theatres
    put.zone = "Recovery"
    width = put.row(x, y, [("PBTR-RS1", 6)], UP)[0]
    base = ["SSTN-10", ("BHWS-B", 3), "BRES", "BLIN", ("BMEQ", 2), "BBW", "BBEV-OP"]
    base_depth = put.size(base, DOWN)[1]
    put.row(x, y + bay_depth + 2.0, base, DOWN)
    y_second = y + bay_depth + base_depth + 4.0
    put.row(x, y_second, [("PBTR-RS1", 5)], DOWN)
    recovery_top = y_second + bay_depth
    put.zone = "Clinical support"
    services = ["CLN-10", ("MED-14", 2), "DTUR-12", "WCAC"]
    width, depth = put.row(x, y_support, services, UP)


def plan_emergency(put):
    front = [
        ("Entry and waiting", [
            (["AIRLE-12", "WAIT-30", "PAR"], UP),
            (["BVM-3", "BWD-1", ("WCPU", 3), "WCAC"], UP),
        ]),
        ("Triage and registration", [
            (["RECL-15", ("TRIAGE-2", 3)], DOWN),
            (["BHW", "BMEQ", "BLIN"], DOWN),
        ]),
        ("Ambulance entry", [
            (["AIRLE-12", ("PBAT", 3), "BHWS-B"], DOWN),
        ]),
    ]
    treatment = [
        ("Ambulatory care", [
            ([("PBTR-FT", 9)], UP),
            (["SSTN-10", ("BHWS-B", 3), "BLIN", "BMEQ", "WCPT", "WCAC"], DOWN),
            (["WAIT-SUB", ("CONS", 3), "CONS-ENT-OP", "PLST"], UP),
        ]),
        ("Paediatric", [
            ([("PBTR-A", 4), ("isolation bay", 2)], UP),
            (["SSTN-10", "MED-14", "CLN-10", "DTUR-10", "BHWS-B", "BMEQ", "BBEV-OP"], DOWN),
            (["WAIT-SUB", "PLAP-10", "PROC", ("WCAC", 2), "SHAC"], DOWN),
        ]),
        ("Resuscitation", [
            ([("PBTR-R", 3)], DOWN),
            (["MED-14", "CLN-10", "INTV", "OFF-WI-5", ("BMEQ", 2)], DOWN),
        ]),
    ]
    acute = [
        ("Acute treatment", [
            ([("PBTR-A", 7)], UP),
            (["SSTN-20", "OFF-CLN", "MED-14", "CLN-10", ("BHWS-B", 3), "BRES", "BLIN"], DOWN),
            (["DTUR-10", "BPATH", "BPTS", "BBEV-OP", ("BMEQ", 2), "INTV"], UP),
            ([("PBTR-A", 7)], DOWN),
        ]),
        ("Isolation and patient amenities", [
            (["isolation bay with anteroom", ("isolation bay", 2), "ENS-BA"], UP),
            ([("WCPT", 2), "WCAC", "SHAC"], DOWN),
        ]),
    ]
    rear = [
        ("Staff", [
            (["SRM-15", "CHST-35", "MEET-L-30"], UP),
            (["MEET-12", "OFF-S12", "PAR", "WCAC", "BPROP", ("WCST", 2)], DOWN),
        ]),
        ("Support", [
            (["STGN", "STEQ-20", "DISP-10", "CLRM-10"], UP),
        ]),
        ("Short stay", [
            ([("PBTR-NA", 6), "isolation bay", "ENS-ST-C"], UP),
            (["SSTN-10", "MED-14", "CLN-10", "DTUR-10", ("BHWS-B", 3), "BRES"], DOWN),
            (["STEQ-14", "BMT-4", "BBEV-OP", "BLIN", "ENS-ACC"], UP),
            ([("PBTR-NA", 5)], DOWN),
        ]),
    ]

    x = 0.0
    for zones in [front, treatment, acute, rear]:
        x = column(put, x, zones)


def plan_icu(put):
    family = ("Family and entry", [
        (["RECL-10", "WAIT-30", "PAR"], UP),
        (["BVM-3", "BWD-1", "WCPU", "WCAC", "BPROP"], DOWN),
        (["INTV", "MEET-L-20", "LNPF-20", "OVES"], DOWN),
    ])
    support = ("Clinical support", [
        (["MED-14", ("CLN-10", 2), "STEQ-20", "STGN", "DTUR-12", "CLUP-7", "CLRM-5", "DISP-10",
          ("WCST", 2), "BBEV-OP", "BMT-4"], UP),
    ])
    pod = ("Patient pod", [
        ([("PBIC", 4), ("icu single", 2)], UP),
        (["SSTN-20", "OFF-CLN", ("BHWS-A", 2), "BLIN", "BRES", "BPATH", "BPTS", ("BMEQ", 3), "BBW", "BATH"], DOWN),
        ([("1BR-IC", 4), "icu single", "ANRM", "icu single after anteroom"], DOWN),
    ])
    staff = ("Staff", [
        (["SRM-15", "CHST-35"], UP),
        (["MEET-L-15"], DOWN),
    ])

    x = 0.0
    for zones in [[family], [support, pod], [staff]]:
        x = column(put, x, zones)


def plan_neonatal(put):
    entry = ("Entry and waiting", [
        (["RECL-10", "WAIT-10"], UP),
        (["BVM-3", "BWD-1", "WCPU", "WCAC", "BPROP"], UP),
    ])
    family = ("Family support", [
        (["PAR", "PAR", "LAUN-PT", "PLAP-10"], UP),
        (["INTV", ("OVES", 3), "CONS"], DOWN),
    ])
    support = ("Clinical support", [
        (["MED-14", "CLN-10", ("STEQ-20", 2), ("STEQ-14", 2), "DTUR-10", "ECL-10", "CLRM-5", "DISP-10"], UP),
    ])
    pod = ("Patient pod", [
        ([("NBIC-HD", 8)], UP),
        (["SSTN-14", "OFF-CLN", ("BHWS-A", 5), "BPATH", "BPTS", "BRES", ("BMEQ", 2), "BLIN"], DOWN),
        ([("NBIC-HD", 8), "ANRM", "PROC"], DOWN),
    ])
    staff = ("Staff", [
        (["SRM-15", "CHST-10"], UP),
        (["MEET-L-15"], DOWN),
    ])

    x = 0.0
    for zones in [[entry, family], [support, pod], [staff]]:
        x = column(put, x, zones)


def plan_maternity(put):
    entry = ("Entry and waiting", [
        (["RECL-10", "WAIT-10", "PAR"], UP),
        (["BVM-3", "BWD-1", ("WCPU", 2), "WCAC"], UP),
    ])
    assessment = ("Acute assessment", [
        ([("WAIT-10", 2), "WAIT-SUB", "INTV", ("CONS", 5)], UP),
        (["SSTN-10", "OFF-CLN", "CLN-MED-20", "CLN-10", "DTUR-10", "STGN", "CLRM-5", "DISP-8"], DOWN),
        (["BHWS-B", "BHWS-B", "BMEQ", "BLIN", "BRES", "BPTS", "BWC", "BBEV-OP", "CLUP-7", "WCPT", "ENS-ACC"], UP),
        ([("PBTR-H-9", 8)], DOWN),
        ([("assessment", 4), "PROC", "ULTR"], DOWN),
    ])
    birth = ("Birth suite", [
        ([("birth", 5)], UP),
        (["SSTN-14", "OFF-CLN", "MED-14", "CLN-MED-20", "CLN-10", "DTUR-10", "BPATH", ("BHWS-B", 4),
          ("BMEQ", 2), ("BLIN", 2), ("BBW", 2), "BRES"], DOWN),
        ([("STEQ-14", 2), "STGN", "CLRM-5", "DISP-10", ("LNPT-10", 2), "BBEV-ENC", "OFF-S9"], UP),
        ([("birth", 5)], DOWN, 3.0),
    ])
    inpatient = ("Inpatient unit", [
        ([("single", 12), "single accessible"], UP),
        (["SSTN-14", "OFF-CLN", "MED-14", "CLN-10", "DTUR-12", ("BHWS-B", 2), ("BLIN", 2), ("BMEQ", 3),
          "BRES", "BMT-4"], DOWN),
        ([("STEQ-14", 2), "STGN", "CLRM-5", "DISP-10", ("LNPT-10", 2), "BBEV-OP", "isolation"], UP),
        ([("single", 12)], DOWN),
    ])
    staff = ("Staff", [
        (["MEET-L-20", "SRM-15", "OFF-S9"], UP),
        ([("WCST", 2), "SHST", "BPROP", "STFS-10"], DOWN),
    ])

    x = 0.0
    for zones in [[entry, assessment], [birth], [inpatient], [staff]]:
        x = column(put, x, zones)


# name (also the unit's level), plan, and rooms of the schedule which the standard rooms have nothing for
UNITS = [
    ("Inpatient Unit - Adult Acute 32 Beds", plan_inpatient, []),
    ("Operating Suite - 8 Theatres", plan_operating, [
        "Patient property bay",
        "Exit bays",
        "AV server cupboards",
        "Anaesthetic and Biomedical workroom",
    ]),
    ("Emergency Unit - 36 Bays", plan_emergency, [
        "Ambulance decontamination shower",
        "Ambulance write up",
        "Bariatric acute treatment bay",
        "Safe assessment room",
        "Store - Orthotics and Mobility Aids",
        "Bay - PPE",
        "Outdoor space",
    ]),
    ("Intensive Care Unit - Adult 12 Beds", plan_icu, [
        "Activity area (shared)",
        "Decentralised staff workstations",
        "Bay - Bulk Fluids",
        "Respiratory / biomedical workroom",
        "Outdoor area and its airlock",
        "Workroom - Telehealth",
        "Bay - Multifunction Device",
    ]),
    ("Neonatal Care Unit - 16 Cots", plan_neonatal, [
        "Family bereavement room",
        "Parent / newborn rooms (2): their ensuites are placed",
        "Family lounge",
        "Parent resource area",
        "Bathing / examination area",
        "Milk preparation and clean up rooms",
        "Biomedical workroom",
        "Store - Gases",
        "Bay - Storage",
        "Bay - Multifunction Device",
    ]),
    ("Maternity Unit - 28 Beds 10 Birth Rooms", plan_maternity, [
        "Assessment rooms (3) and their ensuites",
        "Family bereavement rooms",
        "Bay - PPE",
        "Neonatal resuscitation rooms",
        "Bay - Storage",
        "Newborn bathing room",
        "Multipurpose / parent education room",
        "Milk preparation and storage",
        "Bay - Multifunction Device",
    ]),
]


# ------------------------------------------- the samples ----------------------------------------


def name_of(element):
    return Element.Name.GetValue(element)


def symbol_name(symbol):
    return u"{} : {}".format(symbol.FamilyName, name_of(symbol))


def room_number(room):
    return room.get_Parameter(BuiltInParameter.ROOM_NUMBER).AsString()


def door_width(symbol):
    parameter = symbol.get_Parameter(BuiltInParameter.DOOR_WIDTH)
    width = parameter.AsDouble() / MM if parameter is not None else 0.0
    return width if width > 0 else 1000.0


def sample_rooms(doc):
    """code -> sample room of the standard components model."""

    levels = dict((l.Id, l.Name) for l in get_levels_in_model(doc))
    return dict(
        (room_number(r), r)
        for r in get_all_rooms(doc)
        if r.Location is not None and r.Area > 0 and levels.get(r.LevelId) == SOURCE_LEVEL
    )


def read_components(doc, codes):
    """The sample rooms as plain numbers, millimetres from each room's point."""

    rooms = sample_rooms(doc)
    level = next(l for l in get_levels_in_model(doc) if l.Name == SOURCE_LEVEL)
    walls = [w for w in FilteredElementCollector(doc).OfClass(Wall) if w.LevelId == level.Id]
    walls = [
        (w, w.Location.Curve.GetEndPoint(0), w.Location.Curve.GetEndPoint(1), w.Width / MM, w.Name)
        for w in walls
        if w.CurtainGrid is None and isinstance(w.Location.Curve, Line)
    ]
    doors = [
        d
        for d in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Doors).WhereElementIsNotElementType()
        if d.LevelId == level.Id and d.Host is not None and hasattr(d.Location, "Point")
    ]
    ceilings = [
        (c, c.get_BoundingBox(None))
        for c in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Ceilings).WhereElementIsNotElementType()
        if c.LevelId == level.Id
    ]

    components = {}
    heights = []
    for code in codes:
        room = rooms[code]
        origin = room.Location.Point
        box = room.get_BoundingBox(None)

        def rel(point):
            return ((point.X - origin.X) / MM, (point.Y - origin.Y) / MM)

        loops, hosts = [], set()
        for loop in room.GetBoundarySegments(SpatialElementBoundaryOptions()):
            edges = []
            for segment in loop:
                element = doc.GetElement(segment.ElementId)
                if isinstance(element, Wall):
                    kind = "w"
                    hosts.add(element.Id)
                else:
                    kind = "sep" if isinstance(element, CurveElement) else "none"
                curve = segment.GetCurve()
                edges.append(rel(curve.GetEndPoint(0)) + rel(curve.GetEndPoint(1)) + (kind,))
            loops.append(edges)

        def near(a, b, reach):
            return not (
                max(a.X, b.X) < box.Min.X - reach or min(a.X, b.X) > box.Max.X + reach
                or max(a.Y, b.Y) < box.Min.Y - reach or min(a.Y, b.Y) > box.Max.Y + reach
            )

        component = {
            "name": room.get_Parameter(BuiltInParameter.ROOM_NAME).AsString(),
            "area": room.Area * 0.09290304,
            "loop": max(loops, key=len),
            "walls": [rel(a) + rel(b) + (width, name) for _, a, b, width, name in walls if near(a, b, 5.0)],
            "doors": [],
            "ceiling": None,
        }
        for door in doors:
            point = door.Location.Point
            if door.Host.Id in hosts and near(point, point, 0.7):
                component["doors"].append({
                    "at": rel(point),
                    "symbol": symbol_name(door.Symbol),
                    "width": door_width(door.Symbol),
                    "facing": (door.FacingOrientation.X, door.FacingOrientation.Y),
                    "hand": (door.HandOrientation.X, door.HandOrientation.Y),
                })
        own = []
        for ceiling, extent in ceilings:
            middle = (extent.Min + extent.Max) * 0.5
            if box.Min.X < middle.X < box.Max.X and box.Min.Y < middle.Y < box.Max.Y:
                type_name = name_of(doc.GetElement(ceiling.GetTypeId()))
                size = (extent.Max.X - extent.Min.X) * (extent.Max.Y - extent.Min.Y)
                offset = ceiling.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM).AsDouble()
                own.append(("bulkhead" not in type_name.lower(), size, type_name, offset))
        if own:
            component["ceiling"] = max(own)[2:]

        value = room.LookupParameter(CODE_PARAMETER)
        component["code"] = value.AsString() if value is not None else None
        component["department"] = room.get_Parameter(BuiltInParameter.ROOM_DEPARTMENT).AsString()
        upper = room.UpperLimit or level
        component["height"] = upper.Elevation + room.LimitOffset - level.Elevation
        heights.extend(
            w.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).AsDouble()
            for w, a, b, _, name in walls if name == WALL_TYPE and near(a, b, 0.5)
        )
        components[code] = component

    # one height for every wall: the one most sample walls have
    rounded = [round(h, 3) for h in heights]
    return components, max(set(rounded), key=rounded.count)


def find_source(doc, codes):
    """
    The standard components model: the file itself, another open file, or SOURCE_MODEL.

    :return: the document (or None) and whether it was opened here
    """

    application = doc.Application
    for candidate in [doc] + [d for d in application.Documents if not d.IsFamilyDocument]:
        if codes <= set(sample_rooms(candidate)):
            return candidate, False
    if SOURCE_MODEL and os.path.isfile(SOURCE_MODEL):
        progress(u"Opening {}".format(SOURCE_MODEL))
        return application.OpenDocumentFile(SOURCE_MODEL), True
    return None, False


# ------------------------------------------- types ----------------------------------------------


class UseExistingTypes(IDuplicateTypeNamesHandler):
    def OnDuplicateTypeNamesFound(self, args):
        return DuplicateTypeAction.UseDestinationTypes


def types_by_name(doc):
    walls = dict((name_of(t), t) for t in FilteredElementCollector(doc).OfClass(WallType))
    ceilings = dict((name_of(t), t) for t in FilteredElementCollector(doc).OfClass(CeilingType))
    doors = dict(
        (symbol_name(t), t)
        for t in FilteredElementCollector(doc).OfClass(FamilySymbol).OfCategory(BuiltInCategory.OST_Doors)
    )
    return {"wall": walls, "ceiling": ceilings, "door": doors}


def bring_types(source, doc, components):
    """Copies the wall type, ceiling types and door types the units need into the file."""

    needed = {
        "wall": set([WALL_TYPE]),
        "ceiling": set(c["ceiling"][0] for c in components.values() if c["ceiling"]),
        "door": set(d["symbol"] for c in components.values() for d in c["doors"]),
    }
    have = types_by_name(doc)
    if source.Equals(doc):
        return have
    theirs = types_by_name(source)
    ids = [theirs[kind][name].Id for kind in needed for name in needed[kind]
           if name not in have[kind] and name in theirs[kind]]
    if ids:
        options = CopyPasteOptions()
        options.SetDuplicateTypeNamesHandler(UseExistingTypes())
        step = in_one_step(
            doc, "Types",
            lambda: copy_types(source, doc, List[ElementId](ids), options),
        )
        if not step.status:
            progress(u"PROBLEM copying types: {}".format(step.message))
        progress("{} wall, ceiling and door types copied into the file".format(len(ids)))
    return types_by_name(doc)


def copy_types(source, doc, ids, options):
    ElementTransformUtils.CopyElements(source, ids, doc, Transform.Identity, options)
    return Result()


def add_code_parameter(source, doc):
    """Gives rooms the shared parameter which holds the room code, if the file lacks it."""

    bindings = doc.ParameterBindings.ForwardIterator()
    while bindings.MoveNext():
        if bindings.Key.Name == CODE_PARAMETER:
            return
    shared = next(
        (p for p in FilteredElementCollector(source).OfClass(SharedParameterElement) if p.Name == CODE_PARAMETER),
        None,
    )
    application = doc.Application
    previous = application.SharedParametersFilename
    path = os.path.join(os.environ.get("TEMP", "."), "aushfg_shared_{}.txt".format(uuid.uuid4().hex))
    try:
        with io.open(path, "w", encoding="utf-8") as handle:
            handle.write(u"")
        application.SharedParametersFilename = path
        group = application.OpenSharedParameterFile().Groups.Create("Rooms")
        options = ExternalDefinitionCreationOptions(CODE_PARAMETER, SpecTypeId.String.Text)
        options.GUID = shared.GuidValue if shared is not None else Guid.NewGuid()
        definition = group.Definitions.Create(options)

        def bind():
            categories = CategorySet()
            categories.Insert(doc.Settings.Categories.get_Item(BuiltInCategory.OST_Rooms))
            doc.ParameterBindings.Insert(definition, application.Create.NewInstanceBinding(categories))
            return Result()

        step = in_one_step(doc, "Parameter " + CODE_PARAMETER, bind)
        if not step.status:
            progress(u"PROBLEM adding {}: {}".format(CODE_PARAMETER, step.message))
    finally:
        application.SharedParametersFilename = previous or ""
        if os.path.isfile(path):
            os.remove(path)


# ------------------------------------------- building -------------------------------------------


def point(x, y, elevation):
    return XYZ(x * MM, y * MM, elevation)


def line(s, elevation):
    return Line.CreateBound(point(s[0], s[1], elevation), point(s[2], s[3], elevation))


def make_level(doc, name, elevation, made):
    """The unit's level and a floor plan of it (separation lines are drawn in a view)."""

    result = Result()
    levels = list(get_levels_in_model(doc))
    level = next((l for l in levels if l.Name == name), None)
    if level is None:
        while any(abs(l.Elevation - elevation) < 100 * MM for l in levels):
            elevation += UNIT_LEVEL_STEP * 1000 * MM
        level = Level.Create(doc, elevation)
        level.Name = name
    elif any(w.LevelId == level.Id for w in FilteredElementCollector(doc).OfClass(Wall)):
        result.update_sep(False, u"Level '{}' already has walls on it".format(name))
        return result
    view = next(
        (v for v in FilteredElementCollector(doc).OfClass(ViewPlan)
         if not v.IsTemplate and v.GenLevel is not None and v.GenLevel.Id == level.Id),
        None,
    )
    if view is None:
        plan_type = next(
            t for t in FilteredElementCollector(doc).OfClass(ViewFamilyType)
            if t.ViewFamily == ViewFamily.FloorPlan
        )
        view = ViewPlan.Create(doc, plan_type.Id, level.Id)
        try:
            view.Name = name
        except Exception:
            pass  # a view of that name exists: Revit's own name will do
    made.extend([level, view])
    return result


def build_walls(doc, plan, wall_type, height, level, walls):
    for s in plan["walls"]:
        walls.append(Wall.Create(doc, line(s, level.Elevation), wall_type.Id, level.Id, height, 0.0, False, False))
    return Result()


def build_doors(doc, plan, symbols, level, walls, made):
    result = Result()
    for door in plan["doors"]:
        symbol = symbols.get(door["symbol"])
        if symbol is None:
            result.update_sep(False, u"no door type " + door["symbol"])
            continue
        if not symbol.IsActive:
            symbol.Activate()
        x, y = door["at"]
        made.append((doc.Create.NewFamilyInstance(
            point(x, y, level.Elevation), symbol, walls[door["wall"]], level, StructuralType.NonStructural), door))
    doc.Regenerate()
    # hung as the sample has it
    for instance, door in made:
        facing = instance.FacingOrientation
        if facing.X * door["facing"][0] + facing.Y * door["facing"][1] < 0 and instance.CanFlipFacing:
            instance.flipFacing()
    doc.Regenerate()
    for instance, door in made:
        hand = instance.HandOrientation
        if hand.X * door["hand"][0] + hand.Y * door["hand"][1] < 0 and instance.CanFlipHand:
            instance.flipHand()
    return result


def build_openings(doc, plan, level, view):
    curves = CurveArray()
    for s in plan["openings"]:
        curves.Append(line(s, level.Elevation))
    if curves.Size:
        doc.Create.NewRoomBoundaryLines(SketchPlane.Create(doc, level.Id), curves, view)
    return Result()


def build_rooms(doc, plan, components, unit, level, made):
    # many rooms share a code: number them '<code>__<unit>_<n>' so that no two numbers are the same
    used = {}
    for sample, code, x, y, fitted in plan["rooms"]:
        component = components[sample]
        used[code] = used.get(code, 0) + 1
        room = doc.Create.NewRoom(level, UV(x * MM, y * MM))
        room.get_Parameter(BuiltInParameter.ROOM_NAME).Set(component["name"])
        room.get_Parameter(BuiltInParameter.ROOM_NUMBER).Set(u"{}__{}_{}".format(code, unit, used[code]))
        if component["department"]:
            room.get_Parameter(BuiltInParameter.ROOM_DEPARTMENT).Set(component["department"])
        parameter = room.LookupParameter(CODE_PARAMETER)
        if parameter is not None and component["code"]:
            parameter.Set(component["code"])
        room.get_Parameter(BuiltInParameter.ROOM_UPPER_LEVEL).Set(level.Id)
        if component["height"] > 0:
            room.LimitOffset = component["height"]
        made.append((room, sample, code, fitted))
    return Result()


def build_ceilings(doc, components, types, level, rooms, problems):
    """One ceiling to a room, to its boundary, of the type and height its sample has."""

    doc.Regenerate()
    count = 0
    for room, sample, code, _ in rooms:
        ceiling = components[sample]["ceiling"]
        if ceiling is None or room.Area <= 0:
            continue
        type_name, offset = ceiling
        try:
            loops = List[CurveLoop]()
            for loop in room.GetBoundarySegments(SpatialElementBoundaryOptions()):
                curves = CurveLoop()
                for segment in loop:
                    curves.Append(segment.GetCurve())
                loops.Add(curves)
            made = Ceiling.Create(doc, loops, types[type_name].Id, level.Id)
            made.get_Parameter(BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM).Set(offset)
            count += 1
        except Exception as e:
            problems.append(u"{}: no ceiling ({})".format(code, e))
    progress("{} ceilings".format(count))
    return Result()


def check(components, rooms, doors, problems):
    """Every room enclosed, about the size of its sample, and with a door if its sample has one."""

    points = [d.Location.Point for d, _ in doors]
    for room, sample, code, fitted in rooms:
        component = components[sample]
        area = room.Area * 0.09290304
        if area <= 0:
            problems.append(u"{}: not enclosed, or shares its space".format(code))
            continue
        # a room inside another's walls takes what those walls leave
        if not fitted and sample == code and abs(area - component["area"]) > max(0.15 * component["area"], 0.4):
            problems.append(u"{}: {:.1f} m2, sample {:.1f} m2".format(code, area, component["area"]))
        box = room.get_BoundingBox(None)
        reach = 300 * MM
        if component["doors"] and not any(
            box.Min.X - reach < p.X < box.Max.X + reach and box.Min.Y - reach < p.Y < box.Max.Y + reach
            for p in points
        ):
            problems.append(u"{}: no door".format(code))


def level_warnings(doc, level):
    """Revit's warnings about elements of the level."""

    count = {}
    for warning in doc.GetWarnings():
        for element_id in warning.GetFailingElements():
            element = doc.GetElement(element_id)
            if element is not None and element.LevelId == level.Id:
                text = warning.GetDescriptionText()
                count[text] = count.get(text, 0) + 1
                break
    return count


def build_unit(doc, number, name, plan_function, components, height, types):
    """:return: list of problems"""

    placer = Placer(components)
    plan_function(placer)
    plan = wall_plan(placer.placed)
    unit = name.split()[0].lower()
    progress(u"{}: {} walls, {} doors, {} separation lines, {} rooms".format(
        name, len(plan["walls"]), len(plan["doors"]), len(plan["openings"]), len(plan["rooms"])))

    problems, on_level, walls, doors, rooms = [], [], [], [], []
    elevation = (FIRST_UNIT_ELEVATION + number * UNIT_LEVEL_STEP) * 1000 * MM

    def step(label, action):
        result = in_one_step(doc, u"{}: {}".format(unit, label), action)
        if not result.status:
            problems.append(u"{}: {}".format(label, result.message))
            progress(u"PROBLEM {}: {}".format(label, result.message))
        return result.status

    if not step("level", lambda: make_level(doc, name, elevation, on_level)):
        return problems
    level, view = on_level
    wall_type = types["wall"][WALL_TYPE]
    if not step("walls", lambda: build_walls(doc, plan, wall_type, height, level, walls)):
        return problems
    progress("walls done")
    if not step("doors", lambda: build_doors(doc, plan, types["door"], level, walls, doors)):
        del doors[:]
    step("separation lines", lambda: build_openings(doc, plan, level, view))
    progress("doors and separation lines done")
    if not step("rooms", lambda: build_rooms(doc, plan, components, unit, level, rooms)):
        return problems
    step("ceilings", lambda: build_ceilings(doc, components, types["ceiling"], level, rooms, problems))
    check(components, rooms, doors, problems)
    for text, count in sorted(level_warnings(doc, level).items(), key=lambda i: -i[1]):
        progress(u"WARNING {} x {}".format(count, text))
    return problems


def save(doc):
    folder = os.path.dirname(doc.PathName) or os.path.join(os.environ.get("USERPROFILE", ""), "Documents")
    path = os.path.join(folder, u"aushfg_units_{}.rvt".format(time.strftime("%Y%m%d_%H%M%S")))
    try:
        options = SaveAsOptions()
        options.OverwriteExistingFile = False
        doc.SaveAs(path, options)
        progress(u"Saved {}".format(path))
        return True
    except Exception as e:
        progress(u"NOT SAVED: {}".format(e))
        return False


def main(doc, only=None):
    """
    Builds the units in the file.

    :param only: list of first words of unit names, e.g. ["inpatient"]. All if None.
    """

    STARTED[0] = time.time()
    result = Result()
    units = [
        (number, name, plan_function, missing)
        for number, (name, plan_function, missing) in enumerate(UNITS)
        if only is None or name.split()[0].lower() in only
    ]
    wanted = Codes()
    for _, _, plan_function, _ in units:
        plan_function(wanted)

    source, opened = find_source(doc, wanted.codes)
    if source is None:
        message = u"No standard components model: open it, or set SOURCE_MODEL at the top of the script"
        progress(u"RESULT: FAIL, " + message)
        result.update_sep(False, message)
        return result
    failures = []
    try:
        progress(u"Reading {} sample rooms from {}".format(len(wanted.codes), source.Title))
        components, height = read_components(source, wanted.codes)
        types = bring_types(source, doc, components)
        add_code_parameter(source, doc)
    finally:
        if opened:
            source.Close(False)
    if WALL_TYPE not in types["wall"]:
        message = u"Wall type not found: " + WALL_TYPE
        progress(u"RESULT: FAIL, " + message)
        result.update_sep(False, message)
        return result

    for number, name, plan_function, missing in units:
        try:
            problems = build_unit(doc, number, name, plan_function, components, height, types)
        except Exception as e:
            problems = [u"stopped: {}".format(e)]
        for text in problems:
            progress(u"PROBLEM " + text)
        for text in missing:
            progress(u"LEFT OUT, no room for it in the model: {}".format(text))
        progress(u"{}: {} ({} problems)".format("PASS" if not problems else "FAIL", name, len(problems)))
        failures.extend(u"{}: {}".format(name, text) for text in problems)

    saved = save(doc) if SAVE_RESULT else False
    passed = not failures and (saved or not SAVE_RESULT)
    progress("RESULT: {} ({} problems, {}, {} warnings in the file)".format(
        "PASS" if passed else "FAIL", len(failures), "saved" if saved else "NOT saved",
        len(list(doc.GetWarnings()))))
    if not passed:
        result.update_sep(False, "; ".join(failures[:10]) or "not saved")
    result.append_message("{} problems".format(len(failures)))
    return result


try:
    revit_application = __revit__  # provided by the IronPython shell
except NameError:
    revit_application = None

if revit_application is not None:
    try:
        main(revit_application.ActiveUIDocument.Document)
    except Exception as e:
        progress(u"RESULT: FAIL, the script stopped: {}".format(e))
