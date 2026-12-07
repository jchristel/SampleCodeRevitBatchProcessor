"""
Placing work plane based (face hosted) family instances inside a transaction the caller already holds: on a level's plane, on
the bottom face of a ceiling or the top face of a floor found at a height, and on the side face of a wall.

Measured in Revit 2026 against instances placed by hand (House A, 198 work plane based instances): every function here reproduced
the original's position to the millimetre, its X axis and its room.

- A floor hosted instance whose face is at a level's height is placed on THE LEVEL'S PLANE, not on the floor above it: the floor
  finish's top face was 70 and 85 mm lower than the level, and the hand placed instances sit on the level.
- A search by nearest height alone is wrong: it put a ceiling instance on a floor 2967 mm below. The searches here take the host's
  kind, the face's direction and a height tolerance, and return None when nothing holds.
- The nearest wall side face is found for a face hosted on a WALL. It is not the face an instance on a wall finish sits on: that
  one is a face of another family instance, and the wall behind it is a few millimetres away.

The positions are in Revit internal units (feet) in the document's project coordinates, as ``Level.ProjectElevation`` is; not
``Level.Elevation``, which is shared.

**The placement calls take no level.** An instance made by them has an empty ``Level`` and ``Schedule Level`` and reads
``Elevation from Level`` 0.0 while standing at its face's height, where one placed by hand has all three. Pass ``schedule_level``,
or call :func:`set_schedule_level_without_transaction_wrapper`, to fill them in. Measured on a ceiling face (15 hand placed
instances had a level, none made by API did): setting ``Schedule Level`` gave an elevation of 2700 mm on a 2700 mm ceiling and the
level, without moving the instance. Setting ``Elevation from Level`` is refused (read only), moving or copying the instance
changes nothing, and the overloads taking a host element put it at height 0, off the face.
"""

#
# License:
#
#
# Revit Batch Processor Sample Code
#
# BSD License
# Copyright 2025, Jan Christel
# All rights reserved.

from duHast.Revit.Common.element_id import get_el_id_int
from duHast.Revit.Family.family_symbol_lookup import activate_symbol_without_transaction_wrapper

from Autodesk.Revit.DB import (
    BuiltInParameter,
    Ceiling,
    FilteredElementCollector,
    Floor,
    HostObjectUtils,
    Level,
    ShellLayerType,
    Wall,
    XYZ,
)

#: Feet in a millimetre.
MM_TO_FEET = 1.0 / 304.8

#: How close a face's normal must be to the wanted one (the dot product of two unit vectors).
NORMAL_MATCH = 0.99


def get_level_at_height(doc, z, tolerance):
    """
    Returns the level whose project elevation is at a height, within a tolerance.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param z: The height (feet, project coordinates).
    :type z: float
    :param tolerance: The largest difference accepted (feet).
    :type tolerance: float

    :return: The nearest level within the tolerance, None if there is none.
    :rtype: Autodesk.Revit.DB.Level or None
    """

    best = None
    best_gap = tolerance
    for level in FilteredElementCollector(doc).OfClass(Level):
        gap = abs(level.ProjectElevation - z)
        if gap <= best_gap:
            best, best_gap = level, gap
    return best


def find_horizontal_face_at_height(doc, point, z, built_in_category_name, tolerance):
    """
    Returns the face of a ceiling (its bottom face) or a floor (its top face) which holds a plan position at a height.

    Nothing is returned for a face at another height, however near the nearest one is: see the module note. The plan position
    is tested against the face's outline, so a face which does not reach it is not found.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param point: The plan position (feet); its Z is not used.
    :type point: Autodesk.Revit.DB.XYZ
    :param z: The height of the face (feet, project coordinates).
    :type z: float
    :param built_in_category_name: 'Ceilings' (bottom faces are searched) or 'Floors' (top faces).
    :type built_in_category_name: str
    :param tolerance: The largest height difference accepted (feet).
    :type tolerance: float

    :raises ValueError: when the category is neither.

    :return: A dictionary with keys 'reference' (Autodesk.Revit.DB.Reference), 'element_id' (int), 'z' (feet) and 'point' (the position on the face); the nearest in height when several qualify; None when none does.
    :rtype: dict or None
    """

    if built_in_category_name == "Ceilings":
        host_class, top = Ceiling, False
    elif built_in_category_name == "Floors":
        host_class, top = Floor, True
    else:
        raise ValueError("category must be 'Ceilings' or 'Floors', got {!r}".format(built_in_category_name))

    best = None
    for host in FilteredElementCollector(doc).OfClass(host_class):
        try:
            references = HostObjectUtils.GetTopFaces(host) if top else HostObjectUtils.GetBottomFaces(host)
        except Exception:
            continue
        for reference in references:
            try:
                face = host.GetGeometryObjectFromReference(reference)
                face_z = face.Origin.Z
                if abs(face_z - z) > tolerance:
                    continue
                on_face = XYZ(point.X, point.Y, face_z)
                projected = face.Project(on_face)
            except Exception:
                continue
            # a position outside the face's outline projects onto its edge, away from the position
            if projected is None or projected.Distance > 1e-4:
                continue
            gap = abs(face_z - z)
            if best is None or gap < best["gap"]:
                best = {"reference": reference, "element_id": get_el_id_int(host.Id), "z": face_z, "point": on_face, "gap": gap}
    if best is not None:
        del best["gap"]
    return best


def find_wall_side_face(doc, point, normal, reach):
    """
    Returns the side face of the nearest wall whose normal points the same way as a direction, within a reach of a position.

    The normal is what tells the two sides of a wall apart; the nearest face alone can be the wrong side. The distance is
    measured in 3D, so a wall which does not reach the position's height is not near.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param point: The position (feet).
    :type point: Autodesk.Revit.DB.XYZ
    :param normal: The wanted face normal, a unit vector.
    :type normal: Autodesk.Revit.DB.XYZ
    :param reach: The largest distance accepted (feet).
    :type reach: float

    :return: A dictionary with keys 'reference' (Autodesk.Revit.DB.Reference), 'element_id' (int), 'distance' (feet) and 'point' (the position projected onto the face); None when no wall face qualifies.
    :rtype: dict or None
    """

    best = None
    for wall in FilteredElementCollector(doc).OfClass(Wall):
        for layer in (ShellLayerType.Interior, ShellLayerType.Exterior):
            try:
                references = HostObjectUtils.GetSideFaces(wall, layer)
            except Exception:
                continue
            for reference in references:
                try:
                    face = wall.GetGeometryObjectFromReference(reference)
                    if face.FaceNormal.DotProduct(normal) < NORMAL_MATCH:
                        continue
                    projected = face.Project(point)
                except Exception:
                    continue
                if projected is None or projected.Distance > reach:
                    continue
                if best is None or projected.Distance < best["distance"]:
                    best = {
                        "reference": reference,
                        "element_id": get_el_id_int(wall.Id),
                        "distance": projected.Distance,
                        "point": projected.XYZPoint,
                    }
    return best


def set_schedule_level_without_transaction_wrapper(doc, instance, level):
    """
    Sets the schedule level of a face or line based instance, which also fills in its level and its elevation from it.

    Needs to be called within an open transaction. The document is regenerated first.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param instance: The instance.
    :type instance: Autodesk.Revit.DB.FamilyInstance
    :param level: The level to give it.
    :type level: Autodesk.Revit.DB.Level

    :return: True when it was set, False when the instance has no such parameter or it is read only.
    :rtype: bool
    """

    doc.Regenerate()
    parameter = instance.get_Parameter(BuiltInParameter.INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM)
    if parameter is None or parameter.IsReadOnly:
        return False
    return parameter.Set(level.Id)


def place_instance_on_face_without_transaction_wrapper(doc, symbol, reference, point, direction, schedule_level=None):
    """
    Places a work plane based family instance on a face or plane reference.

    Needs to be called within an open transaction. The symbol is activated if it is not.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param symbol: The family symbol.
    :type symbol: Autodesk.Revit.DB.FamilySymbol
    :param reference: The face or plane (a level's plane reference counts).
    :type reference: Autodesk.Revit.DB.Reference
    :param point: The position on the face (feet).
    :type point: Autodesk.Revit.DB.XYZ
    :param direction: The way the family's X axis runs along the face; must not be parallel to the face's normal.
    :type direction: Autodesk.Revit.DB.XYZ
    :param schedule_level: A level to give the instance, so its elevation from level is right; None leaves it without one.
    :type schedule_level: Autodesk.Revit.DB.Level

    :raises ValueError: when the direction is parallel to the face's normal (Revit raises an ArgumentException naming 'multiple').

    :return: The new instance.
    :rtype: Autodesk.Revit.DB.FamilyInstance
    """

    activate_symbol_without_transaction_wrapper(doc, symbol)
    try:
        instance = doc.Create.NewFamilyInstance(reference, point, direction, symbol)
    except Exception as e:
        if "parallel to face normal" in str(e):
            raise ValueError("the reference direction is parallel to the face's normal")
        raise
    if schedule_level is not None:
        set_schedule_level_without_transaction_wrapper(doc, instance, schedule_level)
    return instance


def place_instance_on_level_plane_without_transaction_wrapper(doc, symbol, level, point, direction, schedule_level=None):
    """
    Places a work plane based family instance on a level's plane: the instance is hosted on the level.

    Needs to be called within an open transaction. The symbol is activated if it is not.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param symbol: The family symbol.
    :type symbol: Autodesk.Revit.DB.FamilySymbol
    :param level: The level.
    :type level: Autodesk.Revit.DB.Level
    :param point: The position (feet), at the level's height.
    :type point: Autodesk.Revit.DB.XYZ
    :param direction: The way the family's X axis runs along the plane (horizontal).
    :type direction: Autodesk.Revit.DB.XYZ
    :param schedule_level: A level to give the instance (see the module's note); None leaves it without one.
    :type schedule_level: Autodesk.Revit.DB.Level

    :return: The new instance.
    :rtype: Autodesk.Revit.DB.FamilyInstance
    """

    return place_instance_on_face_without_transaction_wrapper(
        doc, symbol, level.GetPlaneReference(), point, direction, schedule_level)
