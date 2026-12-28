"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
This module contains a Revit walls export to DATA class functions.

Walls as data: the plan footprint, the rooms the wall bounds, and the usual property tiers.

The shape is the ceiling export's (a list of footprint polygons, levels, phasing, type and instance
properties). What is a wall's own:

- **The rooms are Revit's answer, not geometry.** A room computes its own boundary and names the wall under
  each stretch of it (`Room.GetBoundarySegments`), so `bounding_room_ids` is exactly that. A wall lies
  ALONGSIDE a room, so an overlap test would find nothing.
- **A wall with no solid still gets a footprint.** A curtain wall or a glass balustrade has no solid in its own
  geometry; its footprint is its location line widened by half its width. A wall whose solid has no flat
  bottom face (a tilted base) gets the same. Never dropped, and never an empty polygon for a wall that has
  a location line.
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
from duHast.Revit.Common.Geometry import solids as rSolid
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
    SpatialElementBoundaryLocation,
    SpatialElementBoundaryOptions,
    Wall,
    XYZ,
)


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


def get_wall_footprint_polygons(doc, wall):
    """
    The wall's plan footprint as data polygons: every piece of its solid's horizontal faces (the slab reader,
    which sorts loops into outer rings, holes and islands), or the location line widened by half the width
    where that finds nothing.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param wall: A revit wall.
    :type wall: Autodesk.Revit.DB.Wall
    :return: Data geometry polygons with the loops as lists of doubles (the form the export carries); empty for a
        wall with neither a solid nor a location line.
    :rtype: list
    """

    try:
        groups = rSolid.get_2d_points_from_solid(wall)
    except Exception:
        groups = []
    if groups:
        return [rCon.convert_xyz_in_data_geometry_polygons(doc, group) for group in groups]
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
