"""
Copy all rooms, walls, floors and ceilings into a 3 x 3 grid (the original plus eight rotated
copies, 600 m apart), then copy everything on level 'RL=0' up to level 'RL=10m'.

Run from an IronPython shell inside Revit 2026. Running it twice duplicates everything again.

Made to run unattended: the model is saved as a new, dated file (the original is never written to)
after the grid copies and again at the end, each copy is checked, and the log ends with PASS or FAIL.
Each grid copy, and each batch of the copy up a level, is committed on its own and saved: one which
fails is left out and reported, the rest are kept.

Rooms which share walls are rotated together, about the centre of those rooms, so a shared wall
stays shared. Floors, ceilings and walls which bound no room go with the nearest set of rooms.
"""

import io
import math
import os
import sys
import time

# Folder which contains the "duHast" folder (the "src" folder of a clone, or the site-packages folder
# duHast was installed into). Leave empty if your shell can import duHast already.
DUHAST_SRC = r""
if DUHAST_SRC and DUHAST_SRC not in sys.path:
    sys.path.append(DUHAST_SRC)

import clr

clr.AddReference("RevitAPI")
clr.AddReference("System")

from System.Collections.Generic import List
from Autodesk.Revit.DB import (
    Level,
    BuiltInCategory,
    BuiltInParameter,
    Ceiling,
    CopyPasteOptions,
    CurveArray,
    CurveElement,
    Element,
    ElementId,
    ElementTransformUtils,
    FilteredElementCollector,
    Floor,
    FailureProcessingResult,
    FailureResolutionType,
    FailureSeverity,
    IFailuresPreprocessor,
    Line,
    SaveAsOptions,
    SketchPlane,
    SpatialElementBoundaryOptions,
    Transaction,
    TransactionStatus,
    Transform,
    UV,
    ViewFamily,
    ViewFamilyType,
    ViewPlan,
    Wall,
    WallKind,
    WallType,
    XYZ,
)

from duHast.Utilities.Objects.result import Result
from duHast.Revit.Common.transaction import (
    in_transaction,
)
from duHast.Revit.Levels.levels import get_levels_in_model
from duHast.Revit.Rooms.rooms import get_all_rooms
from duHast.Revit.Floors.floors import get_all_floor_instances_in_model_by_class
from duHast.Revit.Ceilings.ceilings import get_all_ceiling_instances_in_model_by_class

SOURCE_LEVEL_NAME = "RL=0"
TARGET_LEVEL_NAME = "RL=10m"
# room property which holds the room code, besides the room number
CODE_PARAMETER = "drofus_template_code"
# save the result as a new file beside the model
SAVE_RESULT = True
# curtain walls do not survive being copied: they are made standard walls first. A curtain wall set into
# another wall (a window) is removed instead, so the wall around it closes up.
REPLACE_CURTAIN_WALLS = True
# wall type to use, by name. Empty: the basic wall type the model uses most
REPLACEMENT_WALL_TYPE = ""
# a progress line is written after this many rooms
ROOM_PROGRESS_EVERY = 200
# the check writes a line for each wrong room, up to this many
ROOMS_LISTED = 200

# Progress is printed and also added to this file, which can be read while Revit is busy. Leave empty
# for no file. Revit's window may not repaint until the script ends, the file is still written.
PROGRESS_LOG = os.path.join(
    os.environ.get("USERPROFILE", ""), "Documents", "copy_rooms_grid.log"
)

# Revit works internally in decimal feet
FEET_PER_METRE = 1.0 / 0.3048
GRID_SPACING = 600.0 * FEET_PER_METRE

# (column, row, rotation in degrees anti clockwise). The original stays in cell (0, 0).
COPIES = [
    (1, 0, 45.0),
    (2, 0, 90.0),
    (0, 1, 180.0),
    (1, 1, 270.0),
    (2, 1, 35.0),
    (0, 2, 125.0),
    (1, 2, 200.0),
    (2, 2, 290.0),
]


# ------------------------------------------- progress -------------------------------------------

def get_all_walls_in_model(doc):
    """All wall instances in the model: basic, stacked and curtain."""

    return list(FilteredElementCollector(doc).OfClass(Wall).WhereElementIsNotElementType())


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
            pass  # progress is never worth stopping the copy for


# ------------------------------------------- failures -------------------------------------------

# Revit may delete these to resolve an error: parts of a curtain wall which no longer fit, and dimensions
MAY_BE_DELETED = [
    BuiltInCategory.OST_CurtainWallMullions,
    BuiltInCategory.OST_CurtainWallPanels,
    BuiltInCategory.OST_Dimensions,
]


class HandleFailures(IFailuresPreprocessor):
    """
    Dismisses warnings. Resolves errors which cost nothing that matters: walls which cannot stay joined
    are unjoined, and curtain wall parts which no longer fit are deleted. On any other error the
    transaction is rolled back.
    """

    def __init__(self, doc):
        self.doc = doc
        self.errors = []
        self.fixed = {}
        self.passes = 0

    def PreprocessFailures(self, accessor):
        try:
            return self._handle(accessor)
        except Exception as e:
            # an exception escaping here makes Revit roll back without a word
            self.errors.append(u"failure handling: {}".format(e))
            return FailureProcessingResult.ProceedWithRollBack

    def _minor(self, element_id):
        element = self.doc.GetElement(element_id)
        return (
            element is not None
            and element.Category is not None
            and element.Category.Id in [ElementId(c) for c in MAY_BE_DELETED]
        )

    def _handle(self, accessor):
        self.passes += 1
        resolved = False
        for failure in accessor.GetFailureMessages():
            if failure.GetSeverity() == FailureSeverity.Warning:
                accessor.DeleteWarning(failure)
                continue
            kind = None
            if failure.HasResolutionOfType(FailureResolutionType.DetachElements):
                kind = FailureResolutionType.DetachElements
            elif failure.HasResolutionOfType(
                FailureResolutionType.DeleteElements
            ) and all(self._minor(i) for i in failure.GetFailingElementIds()):
                kind = FailureResolutionType.DeleteElements
            text = failure.GetDescriptionText()
            if kind is None or self.passes > 20:
                self.errors.append(text)
                continue
            failure.SetCurrentResolutionType(kind)
            accessor.ResolveFailure(failure)
            self.fixed[text] = self.fixed.get(text, 0) + 1
            resolved = True
        if self.errors:
            return FailureProcessingResult.ProceedWithRollBack
        if resolved:
            return FailureProcessingResult.ProceedWithCommit
        return FailureProcessingResult.Continue


def in_one_step(doc, name, action):
    """Runs the action in its own transaction. Failing leaves the model as it was before."""

    transaction = Transaction(doc, name)
    failures = HandleFailures(doc)
    options = transaction.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(failures)
    options.SetClearAfterRollback(True)
    transaction.SetFailureHandlingOptions(options)

    def action_then_commit():
        outcome = action()
        progress("{}: committing".format(name))
        return outcome

    result = in_transaction(transaction, action_then_commit)
    if result.status and transaction.GetStatus() != TransactionStatus.Committed:
        result.update_sep(False, "Revit rolled the transaction back")
    if failures.errors:
        result.update_sep(False, "; ".join(sorted(set(failures.errors))))
    for text, count in failures.fixed.items():
        progress(u"{}: resolved {} x {}".format(name, count, text))
    if not result.status:
        progress(u"FAILED {}: {}".format(name, result.message))
    return result


# ------------------------------------------- collecting -------------------------------------------


def is_room_separation_line(element):
    return (
        isinstance(element, CurveElement)
        and element.Category is not None
        and element.Category.Id == ElementId(BuiltInCategory.OST_RoomSeparationLines)
    )


# planning units stand on their own levels from RL 100 m up: they are never copied or rotated
UNIT_LEVELS_FROM = 99000.0 / 304.8  # feet


def below_unit_levels(element):
    box = element.get_BoundingBox(None)
    return box is None or box.Min.Z < UNIT_LEVELS_FROM


def get_elements(doc):
    """
    Walls, floors, ceilings, room separation lines and placed rooms of the model.
    Grouped elements are left out: they can only be copied with their group. So is everything on the
    levels of the planning units.
    """

    walls = [w for w in get_all_walls_in_model(doc) if not w.IsStackedWallMember]
    floors = list(get_all_floor_instances_in_model_by_class(doc))
    ceilings = list(get_all_ceiling_instances_in_model_by_class(doc))
    lines = [
        c
        for c in FilteredElementCollector(doc).OfCategory(
            BuiltInCategory.OST_RoomSeparationLines
        )
    ]
    everything = [e for e in walls + floors + ceilings + lines if below_unit_levels(e)]
    grouped = [e for e in everything if e.GroupId != ElementId.InvalidElementId]
    elements = [e for e in everything if e.GroupId == ElementId.InvalidElementId]
    rooms = [
        r for r in get_all_rooms(doc) if r.Location is not None and r.Location.Point.Z < UNIT_LEVELS_FROM
    ]
    return elements, rooms, len(grouped)


def element_centre(element):
    box = element.get_BoundingBox(None)
    if box is None:
        return None
    return (box.Min + box.Max) * 0.5


def extent_of(elements):
    """Width and depth of the box around the elements, in feet."""

    boxes = [b for b in [e.get_BoundingBox(None) for e in elements] if b is not None]
    if not boxes:
        return 0.0, 0.0
    return (
        max(b.Max.X for b in boxes) - min(b.Min.X for b in boxes),
        max(b.Max.Y for b in boxes) - min(b.Min.Y for b in boxes),
    )


def build_groups(doc, elements, rooms):
    """
    Splits the model into sets of rooms which share walls (or separation lines), and gives every
    element to one set.

    :return: a list of dictionaries with keys 'rooms', 'ids' and 'pivot'.
    """

    parent = {}

    def find(key):
        parent.setdefault(key, key)
        while parent[key] != key:
            parent[key] = parent[parent[key]]
            key = parent[key]
        return key

    room_points = {}
    for room in rooms:
        points = []
        for loop in room.GetBoundarySegments(SpatialElementBoundaryOptions()) or []:
            for segment in loop:
                points.append(segment.GetCurve().GetEndPoint(0))
                bounding = doc.GetElement(segment.ElementId)
                if isinstance(bounding, Wall) and bounding.IsStackedWallMember:
                    bounding = doc.GetElement(bounding.StackedWallOwnerId)
                if isinstance(bounding, Wall) or (
                    bounding is not None and is_room_separation_line(bounding)
                ):
                    parent[find(("e", bounding.Id))] = find(("r", room.Id))
        room_points[room.Id] = points or [room.Location.Point]

    groups = {}
    for room in rooms:
        group = groups.setdefault(
            find(("r", room.Id)), {"rooms": [], "ids": [], "points": []}
        )
        group["rooms"].append(room)
        group["points"].extend(room_points[room.Id])

    if not groups:
        raise ValueError("There is no placed room to rotate about.")

    for group in groups.values():
        xs = [p.X for p in group["points"]]
        ys = [p.Y for p in group["points"]]
        group["pivot"] = XYZ(
            (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0, 0.0
        )

    for element in elements:
        key = find(("e", element.Id))
        if key in groups:
            groups[key]["ids"].append(element.Id)
            continue
        centre = element_centre(element) or XYZ.Zero
        nearest = min(
            groups.values(),
            key=lambda g: math.hypot(
                g["pivot"].X - centre.X, g["pivot"].Y - centre.Y
            ),
        )
        nearest["ids"].append(element.Id)

    return list(groups.values())


# ------------------------------------------- curtain walls -------------------------------------------


def replacement_type(doc, walls):
    if REPLACEMENT_WALL_TYPE:
        for wall_type in FilteredElementCollector(doc).OfClass(WallType):
            if Element.Name.GetValue(wall_type) == REPLACEMENT_WALL_TYPE:
                return wall_type
        raise ValueError("No wall type named " + REPLACEMENT_WALL_TYPE)
    used = {}
    for wall in walls:
        if wall.WallType.Kind == WallKind.Basic:
            used[wall.GetTypeId()] = used.get(wall.GetTypeId(), 0) + 1
    if not used:
        raise ValueError("The model has no basic wall to take a type from.")
    return doc.GetElement(max(used, key=used.get))


def is_set_into(curtain, walls):
    """True if the curtain wall lies within the line of another wall, as a window does."""

    curve = curtain.Location.Curve
    ends = [curve.GetEndPoint(0), curve.GetEndPoint(1)]
    middle = curve.Evaluate(0.5, True)
    for wall in walls:
        if wall.LevelId != curtain.LevelId or wall.WallType.Kind == WallKind.Curtain:
            continue
        host = wall.Location.Curve
        if all(
            host.Project(XYZ(p.X, p.Y, host.GetEndPoint(0).Z)).Distance < wall.Width / 2.0 + 0.1
            for p in ends + [middle]
        ):
            return True
    return False


def replace_curtain_walls(doc, elements, new_ids):
    """Ids of walls Revit made anew while changing their type are added to new_ids."""

    result = Result()
    walls = [e for e in elements if isinstance(e, Wall)]
    curtains = [w for w in walls if w.WallType.Kind == WallKind.Curtain]
    if not curtains:
        return result
    wall_type = replacement_type(doc, walls)
    # decided before any wall changes
    set_in = [is_set_into(w, walls) for w in curtains]
    removed = 0
    for wall, window in zip(curtains, set_in):
        if not wall.IsValidObject:
            continue
        if window:
            doc.Delete(wall.Id)
            removed += 1
        else:
            new_id = wall.ChangeTypeId(wall_type.Id)
            if new_id != ElementId.InvalidElementId:
                new_ids.append(new_id)
    result.append_message(
        u"Curtain walls: {} made '{}', {} set into other walls removed".format(
            len(curtains) - removed, Element.Name.GetValue(wall_type), removed
        )
    )
    return result


# ------------------------------------------- rooms -------------------------------------------


def read_room(doc, room):
    """What is needed to create a copy of a room."""

    level = doc.GetElement(room.LevelId)
    upper = room.UpperLimit or level
    code = room.LookupParameter(CODE_PARAMETER)
    values = {}
    for built_in in [
        BuiltInParameter.ROOM_NUMBER,
        BuiltInParameter.ROOM_NAME,
        BuiltInParameter.ROOM_DEPARTMENT,
        BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS,
    ]:
        parameter = room.get_Parameter(built_in)
        if parameter is not None and parameter.AsString():
            values[built_in] = parameter.AsString()

    return {
        "point": room.Location.Point,
        "level": level,
        "height": upper.Elevation + room.LimitOffset - level.Elevation,
        "base_offset": room.BaseOffset,
        "values": values,
        "code": code.AsString() if code is not None else None,
    }


def numbered(data, copy):
    """The room data with its number made unique: '<original number>__copy_<copy>'."""

    values = dict(data["values"])
    number = values.get(BuiltInParameter.ROOM_NUMBER)
    if number:
        values[BuiltInParameter.ROOM_NUMBER] = u"{}__copy_{}".format(number, copy)
    return dict(data, values=values)


def set_room_values(room, data, level):
    for built_in, value in data["values"].items():
        room.get_Parameter(built_in).Set(value)
    if data["code"]:
        code = room.LookupParameter(CODE_PARAMETER)
        if code is not None:
            code.Set(data["code"])
    room.get_Parameter(BuiltInParameter.ROOM_UPPER_LEVEL).Set(level.Id)
    if data["height"] > 0:
        room.LimitOffset = data["height"]
    room.BaseOffset = data["base_offset"]


def create_rooms(doc, rooms, label):
    """
    :param rooms: list of (room data, level, point)
    """

    for number, (data, level, point) in enumerate(rooms, 1):
        room = doc.Create.NewRoom(level, UV(point.X, point.Y))
        set_room_values(room, data, level)
        if number % ROOM_PROGRESS_EVERY == 0 or number == len(rooms):
            progress("{}: room {} of {}".format(label, number, len(rooms)))


# ------------------------------------------- grid copies -------------------------------------------


def placement_for(group, column, row, angle):
    """Rotates about the rooms' centre, then moves into the grid cell."""

    offset = XYZ(column * GRID_SPACING, row * GRID_SPACING, 0.0)
    rotation = Transform.CreateRotationAtPoint(
        XYZ.BasisZ, math.radians(angle), group["pivot"]
    )
    return Transform.CreateTranslation(offset).Multiply(rotation)


def is_copied_kind(element):
    if isinstance(element, Wall):
        return not element.IsStackedWallMember
    return isinstance(element, (Floor, Ceiling)) or is_room_separation_line(element)


def copy_to_cell(doc, groups, column, row, angle, new_ids):
    """One grid copy of every set of rooms. The ids of what was made are added to new_ids."""

    for group in groups:
        if group["ids"]:
            # one step: floor sketches can fail if rotated after being copied
            for new_id in ElementTransformUtils.CopyElements(
                doc,
                List[ElementId](group["ids"]),
                doc,
                placement_for(group, column, row, angle),
                CopyPasteOptions(),
            ):
                if is_copied_kind(doc.GetElement(new_id)):
                    new_ids.append(new_id)
    return Result()


def make_rooms(doc, rooms, label):
    # the walls need to be in place before rooms can find them
    progress("{}: regenerating".format(label))
    doc.Regenerate()
    create_rooms(doc, rooms, label)
    return Result()


# ------------------------------------------- level copy -------------------------------------------


def set_wall_level(wall, level, base_offset, height):
    wall.get_Parameter(BuiltInParameter.WALL_HEIGHT_TYPE).Set(
        ElementId.InvalidElementId
    )
    wall.get_Parameter(BuiltInParameter.WALL_USER_HEIGHT_PARAM).Set(height)
    wall.get_Parameter(BuiltInParameter.WALL_BASE_CONSTRAINT).Set(level.Id)
    wall.get_Parameter(BuiltInParameter.WALL_BASE_OFFSET).Set(base_offset)


def create_plan_view(doc, level):
    """Room separation lines can only be drawn in a plan view of their level."""

    for view_type in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if view_type.ViewFamily == ViewFamily.FloorPlan:
            view = ViewPlan.Create(doc, view_type.Id, level.Id)
            progress(u"Created a floor plan view for level {}".format(level.Name))
            return view
    raise ValueError("The model has no floor plan view type.")


def copy_up(doc, source, target, ids):
    """Copies those of the elements which are on the source level up to the target level."""

    result = Result()
    rise = target.Elevation - source.Elevation

    elements = [e for e in [doc.GetElement(i) for i in ids] if e is not None]
    on_source = [
        e
        for e in elements
        if e.LevelId == source.Id and not is_room_separation_line(e)
    ]
    lines = [
        e for e in elements if is_room_separation_line(e) and e.LevelId == source.Id
    ]

    if on_source:
        progress("Level copy: copying {} elements".format(len(on_source)))
        new_ids = ElementTransformUtils.CopyElements(
            doc, List[ElementId]([e.Id for e in on_source]), XYZ(0.0, 0.0, rise)
        )
        doc.Regenerate()
        new_elements = [doc.GetElement(i) for i in new_ids]

        # each copy takes its own position and height over to the new level. All are read before any
        # wall moves, which could change its neighbours.
        new_walls = []
        for e in new_elements:
            if isinstance(e, Wall) and not e.IsStackedWallMember:
                new_walls.append(
                    (
                        e,
                        (
                            wall_base(doc, e) - target.Elevation,
                            e.get_Parameter(
                                BuiltInParameter.WALL_USER_HEIGHT_PARAM
                            ).AsDouble(),
                        ),
                    )
                )
        for number, (wall, (base_offset, height)) in enumerate(new_walls, 1):
            set_wall_level(wall, target, base_offset, height)
            if number % 500 == 0 or number == len(new_walls):
                progress(
                    "Level copy: wall {} of {} moved".format(number, len(new_walls))
                )
        progress("Level copy: moving floors and ceilings")

        for e in new_elements:
            # by class, so foundation slabs are included too
            if isinstance(e, Floor):
                offset_name = BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM
            elif isinstance(e, Ceiling):
                offset_name = BuiltInParameter.CEILING_HEIGHTABOVELEVEL_PARAM
            else:
                continue
            # works whether or not the copy changed the element's level
            current_level = doc.GetElement(e.LevelId)
            offset = e.get_Parameter(offset_name)
            wanted = current_level.Elevation + offset.AsDouble() - target.Elevation
            e.get_Parameter(BuiltInParameter.LEVEL_PARAM).Set(target.Id)
            offset.Set(wanted)

    # separation lines belong to a level, so they are drawn again rather than copied
    if lines:
        views = [
            v
            for v in FilteredElementCollector(doc).OfClass(ViewPlan)
            if not v.IsTemplate
            and v.GenLevel is not None
            and v.GenLevel.Id == target.Id
        ]
        if not views:
            views = [create_plan_view(doc, target)]
        curves = CurveArray()
        lift = Transform.CreateTranslation(XYZ(0.0, 0.0, rise))
        for line in lines:
            curves.Append(line.GeometryCurve.CreateTransformed(lift))
        doc.Create.NewRoomBoundaryLines(
            SketchPlane.Create(doc, target.Id), curves, views[0]
        )

    result.append_message(
        "Copied to {}: {} elements".format(target.Name, len(on_source) + len(lines))
    )
    return result


# ------------------------------------------- checking -------------------------------------------

TOLERANCE = 0.05  # feet, about 15 mm
# how far Revit may move the end of a copied wall when it cleans up the joins, about 150 mm
JOIN_TOLERANCE = 0.5


class PointIndex(object):
    """Points filed under a key, found again within the tolerance."""

    def __init__(self):
        self.cells = {}

    def add(self, key, point, value=None):
        cell = (key, int(math.floor(point.X)), int(math.floor(point.Y)))
        self.cells.setdefault(cell, []).append((point, value))

    def find(self, key, point, tolerance=TOLERANCE):
        x, y = int(math.floor(point.X)), int(math.floor(point.Y))
        for i in (x - 1, x, x + 1):
            for j in (y - 1, y, y + 1):
                for other, value in self.cells.get((key, i, j), []):
                    if (
                        abs(other.X - point.X) < tolerance
                        and abs(other.Y - point.Y) < tolerance
                    ):
                        yield other, value


def wall_points(wall):
    curve = wall.Location.Curve
    return [curve.GetEndPoint(0), curve.Evaluate(0.5, True), curve.GetEndPoint(1)]


def wall_base(doc, wall):
    offset = wall.get_Parameter(BuiltInParameter.WALL_BASE_OFFSET).AsDouble()
    return doc.GetElement(wall.LevelId).Elevation + offset


def sketch_points(doc, element):
    sketch = doc.GetElement(element.SketchId)
    if sketch is None:
        return []
    return [curve.GetEndPoint(0) for loop in sketch.Profile for curve in loop]


def read_originals(doc, groups):
    """What the copies have to match. Read before anything changes."""

    originals = []
    for group in groups:
        walls, slabs = [], []
        for element in [doc.GetElement(i) for i in group["ids"]]:
            if isinstance(element, Wall):
                walls.append(
                    (element.LevelId, element.GetTypeId(), wall_points(element),
                     wall_base(doc, element))
                )
            elif isinstance(element, (Floor, Ceiling)):
                slabs.append(
                    (element.LevelId, element.GetTypeId(), sketch_points(doc, element),
                     element.get_BoundingBox(None).Min.Z)
                )
        rooms = [
            (r.LevelId, r.get_Parameter(BuiltInParameter.ROOM_NUMBER).AsString(),
             r.Location.Point, r.Area)
            for r in group["rooms"]
        ]
        originals.append((group, walls, slabs, rooms))
    return originals


def check_copies(doc, originals, source, target, level_copied):
    """
    Looks for every original in every place it should now be.

    :return: {kind: [number expected, number not found or wrong, examples]}
    """

    doc_walls, doc_slabs, doc_rooms = PointIndex(), PointIndex(), PointIndex()
    for wall in get_all_walls_in_model(doc):
        if not wall.IsStackedWallMember:
            doc_walls.add(
                (wall.LevelId, wall.GetTypeId()), wall_points(wall)[1],
                (wall_points(wall), wall_base(doc, wall)),
            )
    for slab in list(get_all_floor_instances_in_model_by_class(doc)) + list(
        get_all_ceiling_instances_in_model_by_class(doc)
    ):
        bottom = slab.get_BoundingBox(None).Min.Z
        for point in sketch_points(doc, slab):
            doc_slabs.add((slab.LevelId, slab.GetTypeId()), point, bottom)
    for room in get_all_rooms(doc):
        if room.Location is not None:
            number = room.get_Parameter(BuiltInParameter.ROOM_NUMBER).AsString()
            doc_rooms.add((room.LevelId, number), room.Location.Point, room.Area)

    totals = dict((kind, [0, 0, []]) for kind in ["walls", "floors and ceilings", "rooms"])

    def count(kind, ok, description):
        totals[kind][0] += 1
        if not ok:
            totals[kind][1] += 1
            if len(totals[kind][2]) < 5:
                totals[kind][2].append(description)

    def same(a, b):
        return abs(a.X - b.X) < JOIN_TOLERANCE and abs(a.Y - b.Y) < JOIN_TOLERANCE

    cells = [(0, 0, 0.0)] + COPIES
    for number, (group, walls, slabs, rooms) in enumerate(originals, 1):
        for cell_number, (column, row, angle) in enumerate(cells):
            if (column, row) == (0, 0):
                move = Transform.Identity
            else:
                move = placement_for(group, column, row, angle)
            where = "column {} row {}".format(column, row)

            def places(level_id):
                yield level_id, 0.0
                if level_copied and level_id == source.Id:
                    yield target.Id, target.Elevation - source.Elevation

            for level_id, type_id, points, base in walls:
                moved = [move.OfPoint(p) for p in points]
                for on, rise in places(level_id):
                    ok = any(
                        abs(z - base - rise) < TOLERANCE
                        and same(found[1], moved[1])
                        and (same(found[0], moved[0]) and same(found[2], moved[2])
                             or same(found[0], moved[2]) and same(found[2], moved[0]))
                        for _, (found, z) in doc_walls.find(
                            (on, type_id), moved[1], JOIN_TOLERANCE
                        )
                    )
                    count("walls", ok, "{}, {}".format(where, doc.GetElement(on).Name))
            for level_id, type_id, points, bottom in slabs:
                moved = [move.OfPoint(p) for p in points]
                for on, rise in places(level_id):
                    ok = all(
                        any(
                            abs(z - bottom - rise) < TOLERANCE
                            for _, z in doc_slabs.find((on, type_id), p)
                        )
                        for p in moved
                    )
                    count("floors and ceilings", ok,
                          "{}, {}".format(where, doc.GetElement(on).Name))
            for level_id, code, point, area in rooms:
                moved = move.OfPoint(point)
                for on, rise in places(level_id):
                    copy = cell_number + (len(COPIES) + 1 if rise else 0)
                    number_there = u"{}__copy_{}".format(code, copy) if copy and code else code
                    ok = any(
                        abs(found - area) < 1.0  # square feet
                        for _, found in doc_rooms.find((on, number_there), moved)
                    )
                    description = u"{} {}, {}".format(number_there, where, doc.GetElement(on).Name)
                    count("rooms", ok, description)
                    if not ok and totals["rooms"][1] <= ROOMS_LISTED:
                        found_areas = [a for _, a in doc_rooms.find((on, number_there), moved)]
                        progress(
                            "Wrong room: {}, area {:.2f} m2, now {}".format(
                                description,
                                area / FEET_PER_METRE ** 2,
                                ", ".join(
                                    "{:.2f} m2".format(a / FEET_PER_METRE ** 2) for a in found_areas
                                )
                                or "not there",
                            )
                        )
        if number % 50 == 0 or number == len(originals):
            progress("Checked set {} of {}".format(number, len(originals)))
    return totals


# ------------------------------------------- saving -------------------------------------------


def result_path(doc):
    folder = os.path.dirname(doc.PathName) or os.path.join(
        os.environ.get("USERPROFILE", ""), "Documents"
    )
    name = os.path.splitext(os.path.basename(doc.PathName))[0] or "model"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    return os.path.join(folder, u"{}_copied_{}.rvt".format(name, stamp))


def save(doc, path):
    """
    Saves as the new file the first time, then saves that file.

    :return: True if the model is saved.
    """

    try:
        if os.path.normcase(doc.PathName) == os.path.normcase(path):
            doc.Save()
        else:
            options = SaveAsOptions()
            options.OverwriteExistingFile = False
            options.MaximumBackups = 1
            doc.SaveAs(path, options)
        progress(u"Saved {}".format(path))
        return True
    except Exception as e:
        progress(u"NOT SAVED: {}".format(e))
        return False


# ------------------------------------------- main -------------------------------------------


# how far above the source level the target level is made, if the model does not have it
TARGET_LEVEL_METRES = 10


def make_target_level(doc, source, made):
    level = Level.Create(doc, source.Elevation + TARGET_LEVEL_METRES * FEET_PER_METRE)
    level.Name = TARGET_LEVEL_NAME
    made.append(level)
    return Result()


def main(doc, only=None):
    """
    :param doc: Current Revit model document.
    :param only: ids of the elements and rooms to work on, everything if None.
    """

    STARTED[0] = time.time()
    progress("Reading the model")
    result = Result()
    levels = dict((level.Name, level) for level in get_levels_in_model(doc))
    if SOURCE_LEVEL_NAME not in levels:
        result.update_sep(False, "Level not found: {}".format(SOURCE_LEVEL_NAME))
        return result
    source = levels[SOURCE_LEVEL_NAME]
    if SAVE_RESULT and doc.IsWorkshared:
        result.update_sep(False, "This script does not save workshared models.")
        return result
    target = levels.get(TARGET_LEVEL_NAME)
    if target is None:
        made = []
        step = in_one_step(
            doc, "Level " + TARGET_LEVEL_NAME, lambda: make_target_level(doc, source, made)
        )
        if not step.status:
            result.update_sep(False, u"Level '{}' could not be made: {}".format(TARGET_LEVEL_NAME, step.message))
            return result
        target = made[0]
        progress(u"The model has no level '{}': made one {} m above '{}'".format(
            TARGET_LEVEL_NAME, TARGET_LEVEL_METRES, SOURCE_LEVEL_NAME))
    path = result_path(doc)

    def read():
        elements, rooms, grouped = get_elements(doc)
        if only is not None:
            elements = [e for e in elements if e.Id in only]
            rooms = [r for r in rooms if r.Id in only]
        return elements, rooms, grouped

    elements, rooms, grouped = read()
    if REPLACE_CURTAIN_WALLS:
        new_ids = []
        swap = in_one_step(
            doc, "Replace curtain walls",
            lambda: replace_curtain_walls(doc, elements, new_ids),
        )
        if not swap.status:
            result.update_sep(False, u"Curtain walls could not be replaced: " + swap.message)
            return result
        if swap.message:
            progress(swap.message)
        if only is not None:
            only = set(only)
            only.update(new_ids)
        elements, rooms, grouped = read()
    progress("Grouping {} elements around {} rooms".format(len(elements), len(rooms)))
    width, depth = extent_of(elements)
    if max(width, depth) > GRID_SPACING:
        warning = (
            "WARNING: the model is {:.0f} x {:.0f} m, larger than the {:.0f} m grid spacing: copies will "
            "overlap and the room check will fail. Increase GRID_SPACING.".format(
                width / FEET_PER_METRE, depth / FEET_PER_METRE, GRID_SPACING / FEET_PER_METRE
            )
        )
        progress(warning)
        result.append_message(warning)
    groups = build_groups(doc, elements, rooms)
    originals = read_originals(doc, groups)
    room_data = [[read_room(doc, r) for r in g["rooms"]] for g in groups]
    result.append_message(
        "Found {} elements and {} rooms in {} set(s) of rooms".format(
            len(elements), len(rooms), len(groups)
        )
    )
    if grouped:
        result.append_message("{} element(s) in Revit groups were left out".format(grouped))

    failed = []
    saved = [True]

    def step(name, action):
        outcome = in_one_step(doc, name, action)
        if not outcome.status:
            failed.append(u"{}: {}".format(name, outcome.message))
        return outcome.status

    def keep():
        if SAVE_RESULT:
            saved[0] = save(doc, path)

    # the grid: each copy is committed on its own
    batches = [("originals", [e.Id for e in elements])]
    done = [None]  # which cells exist: None is where the originals are
    for number, (column, row, angle) in enumerate(COPIES, 1):
        name = "Grid copy {} of {}".format(number, len(COPIES))
        progress("{}: copying, {} degrees".format(name, angle))
        new_ids = []
        if step(name, lambda: copy_to_cell(doc, groups, column, row, angle, new_ids)):
            batches.append((name, new_ids))
            done.append((column, row, angle))
            keep()

    grid_rooms = []
    for cell in done[1:]:
        for group, group_rooms in zip(groups, room_data):
            placement = placement_for(group, *cell)
            for data in group_rooms:
                copy = COPIES.index(cell) + 1
                grid_rooms.append(
                    (numbered(data, copy), data["level"], placement.OfPoint(data["point"]))
                )
    if step("Grid rooms", lambda: make_rooms(doc, grid_rooms, "Grid rooms")):
        keep()

    # up a level, in the same batches
    copied_up = 0
    for name, ids in batches:
        label = "Up a level, {}".format(name)
        if step(label, lambda: copy_up(doc, source, target, ids)):
            copied_up += 1
            keep()

    level_rooms = []
    for cell in done:
        for group, group_rooms in zip(groups, room_data):
            placement = Transform.Identity if cell is None else placement_for(group, *cell)
            for data in group_rooms:
                if data["level"].Id == source.Id:
                    # numbered on after the grid copies: the originals first, then each copy
                    copy = len(COPIES) + 1 + (0 if cell is None else COPIES.index(cell) + 1)
                    level_rooms.append(
                        (numbered(data, copy), target, placement.OfPoint(data["point"]))
                    )
    step("Rooms up a level", lambda: make_rooms(doc, level_rooms, "Rooms up a level"))
    keep()

    progress("Checking the copies")
    totals = check_copies(doc, originals, source, target, copied_up > 0)
    wrong = 0
    for kind, (expected, missing_count, examples) in sorted(totals.items()):
        line = "Check {}: {} of {} in place".format(
            kind, expected - missing_count, expected
        )
        if examples:
            line += ", for example wrong or missing: " + "; ".join(examples)
        progress(line)
        result.append_message(line)
        wrong += missing_count

    passed = not failed and not wrong and saved[0]
    for line in failed:
        result.append_message(u"Failed: " + line)
    if not passed:
        result.update_sep(False, "Not everything succeeded, see the messages above")
    progress(
        "RESULT: {} ({} of {} grid copies, {} step(s) failed, {} wrong or missing, {})".format(
            "PASS" if passed else "FAIL",
            len(done) - 1,
            len(COPIES),
            len(failed),
            wrong,
            "saved" if saved[0] and SAVE_RESULT else "NOT saved",
        )
    )
    return result


try:
    revit_application = __revit__  # provided by the IronPython shell
except NameError:
    revit_application = None

if revit_application is not None:
    try:
        outcome = main(revit_application.ActiveUIDocument.Document)
    except Exception as e:
        progress(u"RESULT: FAIL, the script stopped: {}".format(e))
        raise
    print(outcome.message)
    print("Done" if outcome.status else "Failed, see the messages above")
