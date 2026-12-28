"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
This module contains a Revit walls export to DATA class functions.

Walls as data: the plan footprint, the rooms the wall bounds, and the usual property tiers.

The shape is the ceiling export's (a list of footprint polygons, levels, phasing, type and instance
properties). What is a wall's own:

- **The rooms are Revit's answer, not geometry.** A room computes its own boundary and names the wall under
  each stretch of it (`Room.GetBoundarySegments`), so `bounding_room_ids` is exactly that. A wall lies
  ALONGSIDE a room, so an overlap test would find nothing.
- **The footprint is the wall's underside, not the slab reader's horizontal faces** (see
  `_bottom_face_polygons` for the measurement). A wall with no solid (a curtain wall or a glass balustrade) gets its
  location line widened by half its width, and so does one with no downward facing face. Never dropped, and never
  an empty polygon for a wall that has a location line.
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
"""

#
# License:
#
#
# Revit Batch Processor Sample Code
#
# BSD License
# Copyright 2023, Jan Christel
# All rights reserved.

# Redistribution and use in source and binary forms, with or without modification, are permitted provided that the following conditions are met:

# - Redistributions of source code must retain the above copyright notice, this list of conditions and the following disclaimer.
# - Redistributions in binary form must reproduce the above copyright notice, this list of conditions and the following disclaimer in the documentation and/or other materials provided with the distribution.
# - Neither the name of the copyright holder nor the names of its contributors may be used to endorse or promote products derived from this software without specific prior written permission.
#


from duHast.Revit.Common.element_id import get_el_id_int
from duHast.Revit.Common.level_filter import get_level_id_values, is_on_levels
from duHast.Revit.Common.Geometry import to_data_conversion as rCon
from duHast.Data.Objects.Collectors import data_wall as dWall
from duHast.Data.Objects.Collectors.Properties.Geometry import (
    geometry_polygon_2 as dGeometryPoly,
)
from duHast.Revit.Exports.export_data import (
    get_level_data,
    get_phasing_data,
    get_model_data,
    get_instance_properties,
    get_type_properties,
    get_design_set_data,
)

from Autodesk.Revit.DB import (
    BuiltInCategory,
    BuiltInParameter,
    ElementId,
    FilteredElementCollector,
    GeometryInstance,
    Options,
    PlanarFace,
    Solid,
    SpatialElementBoundaryLocation,
    SpatialElementBoundaryOptions,
    ViewDetailLevel,
    Wall,
    XYZ,
)

# A face counts as a wall's underside when its normal points this far down (cos of the angle from straight down).
# Not -0.99: a wall on a slightly tilted base (measured on House A: -0.99 exactly) still has a footprint.
BOTTOM_FACE_NORMAL_Z = -0.9


def get_all_walls_in_model(doc):
    """
    All wall instances in the model (basic, stacked and curtain), not their types.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :return: The walls.
    :rtype: list of Autodesk.Revit.DB.Wall
    """

    return list(FilteredElementCollector(doc).OfClass(Wall).WhereElementIsNotElementType())


def get_room_ids_by_wall_id(doc):
    """
    Which rooms each wall bounds, as the rooms' own boundary segments name it.

    Placed rooms only (an unplaced or unenclosed room has no boundary). A segment whose element is a wall of
    THIS document counts; one that is a room separation line, names nothing, or names a link instance does
    not (a wall in a linked model is not in this document's export).

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :return: Wall element id (int) -> room element ids (as strings, the form the rooms export uses), in the
        order Revit listed them, each once.
    :rtype: dict
    """

    options = SpatialElementBoundaryOptions()
    # Which face the curve is measured to changes the curve and never the element it names
    options.SpatialElementBoundaryLocation = SpatialElementBoundaryLocation.Finish
    out = {}
    rooms = FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_Rooms).WhereElementIsNotElementType()
    for room in rooms:
        if room.Area <= 0:
            continue
        room_id = str(get_el_id_int(room.Id))
        for loop in room.GetBoundarySegments(options) or []:
            for segment in loop:
                element_id = segment.ElementId
                if element_id == ElementId.InvalidElementId:
                    continue
                if not isinstance(doc.GetElement(element_id), Wall):
                    continue
                listed = out.setdefault(get_el_id_int(element_id), [])
                if room_id not in listed:
                    listed.append(room_id)
    return out


def _location_line_ring(wall):
    """
    The wall's location line widened by half its width, as a closed ring of XYZ (the polygon of a wall with no
    solid). Works for a straight or a curved line: each tessellated point is pushed out along the normal of the
    line there.

    :return: The ring, or an empty list for a wall with no location curve.
    :rtype: list of Autodesk.Revit.DB.XYZ
    """

    location = wall.Location
    curve = getattr(location, "Curve", None)
    if curve is None:
        return []
    points = list(curve.Tessellate())
    if len(points) < 2:
        return []
    half = wall.Width / 2.0
    left = []
    right = []
    for i, point in enumerate(points):
        before = points[max(i - 1, 0)]
        after = points[min(i + 1, len(points) - 1)]
        dx = after.X - before.X
        dy = after.Y - before.Y
        length = (dx * dx + dy * dy) ** 0.5
        if length == 0:
            continue
        nx = -dy / length
        ny = dx / length
        left.append(XYZ(point.X + nx * half, point.Y + ny * half, point.Z))
        right.append(XYZ(point.X - nx * half, point.Y - ny * half, point.Z))
    return left + list(reversed(right))


def _solids_of(geometry):
    """The solids of a geometry element with volume, descending into geometry instances (an in place wall)."""

    for item in geometry:
        if isinstance(item, Solid):
            if item.Volume > 0:
                yield item
        elif isinstance(item, GeometryInstance):
            for solid in _solids_of(item.GetInstanceGeometry()):
                yield solid


def _loop_points(curve_loop):
    """One closed curve loop as XYZ points, arcs tessellated, the repeated joint and the closing point dropped."""

    points = []
    for curve in curve_loop:
        tessellated = list(curve.Tessellate())
        if points and points[-1].DistanceTo(tessellated[0]) < 1e-6:
            tessellated = tessellated[1:]
        points.extend(tessellated)
    if len(points) > 1 and points[0].DistanceTo(points[-1]) < 1e-6:
        points = points[:-1]
    return points


def _signed_area(points):
    area = 0.0
    for i in range(len(points)):
        j = (i + 1) % len(points)
        area += points[i].X * points[j].Y - points[j].X * points[i].Y
    return area / 2.0


def _bottom_face_polygons(wall):
    """
    One data polygon per downward facing planar face of the wall's solids: the largest loop is the outer ring, the
    rest are holes (a face is one connected region, so it has exactly one outer ring).

    **Not the slab reader (`solids.get_2d_points_from_solid`).** That pairs horizontal faces by area, which is right
    for a slab and wrong for a wall, whose biggest faces are its vertical sides: on House A it returned 43 of 178
    footprints as a flattened vertical face with no area. A wall's footprint is its underside. A wall with several
    layers, openings or joins has several such faces (one per layer piece), which overlap or abut, so the reader of
    the result takes their union and never one of them.

    :return: Polygons with XYZ loops (not yet converted to doubles).
    :rtype: list of :class:`.DataGeometryPolygon2`
    """

    options = Options()
    options.ComputeReferences = False
    options.DetailLevel = ViewDetailLevel.Fine
    geometry = wall.get_Geometry(options)
    if geometry is None:
        return []
    polygons = []
    for solid in _solids_of(geometry):
        for face in solid.Faces:
            if not isinstance(face, PlanarFace) or face.FaceNormal.Z > BOTTOM_FACE_NORMAL_Z:
                continue
            loops = [_loop_points(loop) for loop in face.GetEdgesAsCurveLoops()]
            loops = [loop for loop in loops if len(loop) >= 3]
            if not loops:
                continue
            loops.sort(key=lambda loop: abs(_signed_area(loop)), reverse=True)
            polygon = dGeometryPoly.DataGeometryPolygon2()
            polygon.outer_loop = loops[0]
            polygon.inner_loops = loops[1:]
            polygons.append(polygon)
    return polygons


def get_wall_footprint_polygons(doc, wall):
    """
    The wall's plan footprint as data polygons: the wall's downward facing faces, or the location line widened by
    half the width where there are none (a curtain wall or glass balustrade has no solid of its own).

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param wall: A revit wall.
    :type wall: Autodesk.Revit.DB.Wall
    :return: Data geometry polygons with the loops as lists of doubles (the form the export carries); empty for a
        wall with neither a solid nor a location line.
    :rtype: list
    """

    try:
        polygons = _bottom_face_polygons(wall)
    except Exception:
        polygons = []
    if polygons:
        return [rCon.convert_xyz_in_data_geometry_polygons(doc, polygon) for polygon in polygons]
    ring = _location_line_ring(wall)
    if len(ring) < 3:
        return []
    polygon = dGeometryPoly.DataGeometryPolygon2()
    polygon.outer_loop = ring
    polygon.inner_loops = []
    return [rCon.convert_xyz_in_data_geometry_polygons(doc, polygon)]


def populate_data_wall_object(doc, revit_wall, room_ids_by_wall_id):
    """
    A data wall populated from one Revit wall: footprint, rooms it bounds, properties, level (with the base offset),
    model and phasing. Always an object, never None: a wall with no footprint at all comes back with an empty
    polygon list and everything else populated, for the reason `populate_data_ceiling_object` gives.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param revit_wall: A revit wall instance.
    :type revit_wall: Autodesk.Revit.DB.Wall
    :param room_ids_by_wall_id: What `get_room_ids_by_wall_id` answered for this document.
    :type room_ids_by_wall_id: dict
    :return: A data wall.
    :rtype: :class:`.DataWall`
    """

    data_w = dWall.DataWall()
    polygons = get_wall_footprint_polygons(doc, revit_wall)
    if polygons:
        data_w.polygon = polygons
    data_w.bounding_room_ids = list(room_ids_by_wall_id.get(get_el_id_int(revit_wall.Id), []))
    data_w.design_set_and_option = get_design_set_data(doc=doc, element=revit_wall)
    data_w.type_properties = get_type_properties(doc=doc, element=revit_wall)
    data_w.instance_properties = get_instance_properties(revit_wall)
    data_w.level = get_level_data(
        doc=doc,
        element=revit_wall,
        built_in_parameter_def=BuiltInParameter.WALL_BASE_OFFSET,
    )
    data_w.revit_model = get_model_data(doc=doc)
    data_w.phasing = get_phasing_data(doc=doc, element=revit_wall)
    return data_w


def get_all_wall_data(doc, level_ids=None):
    """
    A data wall for each wall in the model, including any with no footprint (empty polygon list).

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param level_ids: Only walls on these levels (Revit level ids as integers) are converted; None for all walls.
    :type level_ids: list of int, optional
    :return: Data wall instances.
    :rtype: list of :class:`.DataWall`
    """

    level_values = get_level_id_values(level_ids)
    room_ids_by_wall_id = get_room_ids_by_wall_id(doc)
    all_wall_data = []
    for wall in get_all_walls_in_model(doc):
        if not is_on_levels(wall, level_values):
            continue
        all_wall_data.append(populate_data_wall_object(doc, wall, room_ids_by_wall_id))
    return all_wall_data
