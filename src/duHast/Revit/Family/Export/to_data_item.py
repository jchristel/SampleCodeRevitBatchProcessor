"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
This module contains Revit family instance export to DataItem functions.

Covers placed family instances belonging to a caller-supplied list of categories
(furniture, equipment, specialty equipment, etc.).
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
# This software is provided by the copyright holder "as is" and any express or implied warranties, including, but not limited to, the implied warranties of merchantability and fitness for a particular purpose are disclaimed.
# In no event shall the copyright holder be liable for any direct, indirect, incidental, special, exemplary, or consequential damages (including, but not limited to, procurement of substitute goods or services; loss of use, data, or profits;
# or business interruption) however caused and on any theory of liability, whether in contract, strict liability, or tort (including negligence or otherwise) arising in any way out of the use of this software, even if advised of the possibility of such damage.
#
#
#

from duHast.Revit.Common.element_id import get_el_id_int
from duHast.Revit.Common.level_filter import get_level_id_values
from Autodesk.Revit.DB import (
    BuiltInCategory,
    BuiltInParameter,
    Element,
    ElementCategoryFilter,
    ElementId,
    FamilyInstance,
    FilteredElementCollector,
    LocationCurve,
    LocationPoint,
    Options,
)

from duHast.Data.Objects.Collectors import data_item as dItem
from duHast.Data.Objects.Collectors.Properties.Geometry import geometry_base
from duHast.Data.Objects.Collectors.Properties.Geometry import geometry_curve
from duHast.Data.Objects.Collectors.Properties.data_level import DataLevel
from duHast.Geometry.matrix import Matrix
from duHast.Revit.Common.Geometry.points import (
    convert_XYZ_to_point3,
    get_point_as_doubles,
)
from duHast.Revit.Common.Geometry.solids import (
    get_oriented_bounding_box_from_family_instance,
)
from duHast.Revit.Common.Geometry.to_data_conversion import (
    convert_bounding_box_to_flattened_2d_points,
    convert_xyz_in_data_geometry_polygons,
)
from duHast.Revit.Exports.export_data import (
    get_design_set_data,
    get_instance_properties,
    get_model_data,
    get_phasing_data,
    get_super_component_id,
    get_type_properties,
)
from duHast.Revit.Family.family_geometry import (
    get_solids_based_bounding_box_from_family_instance,
)
from duHast.Revit.Levels.levels import get_levels_list_ascending
from duHast.Utilities.unit_conversion import convert_imperial_feet_to_metric_mm
from duHast.Utilities.utility import encode_utf8


# ---------------------------------------------------------------------------
# Default category list - callers may supply their own instead.
# ---------------------------------------------------------------------------

DEFAULT_ITEM_CATEGORIES = [
    BuiltInCategory.OST_Furniture,
    BuiltInCategory.OST_FurnitureSystems,
    # Added 2026-09-05 because leaving it out exported the wrong half of the
    # model. Measured on a real document: 87 of 179 nested instances were
    # OST_Furniture components whose SuperComponent was Casework, all one
    # family (Handle_Joinery_FIJO_900). So the joinery HANDLES arrived as
    # first-class items while the casework runs they belong to were absent
    # entirely. Casework is furniture by every definition a room data sheet
    # uses, and a list that admits the components of a thing but not the thing
    # itself is harder to justify than either including or excluding both.
    BuiltInCategory.OST_Casework,
    BuiltInCategory.OST_MechanicalEquipment,
    BuiltInCategory.OST_ElectricalEquipment,
    BuiltInCategory.OST_ElectricalFixtures,
    BuiltInCategory.OST_PlumbingFixtures,
    BuiltInCategory.OST_SpecialityEquipment,
    BuiltInCategory.OST_GenericModel,
]


# ---------------------------------------------------------------------------
# Helper: location point + rotation
# ---------------------------------------------------------------------------

def get_location_xyz(revit_family_instance):
    """
    The point representing where an instance is: the location point of a point based
    instance, the midpoint of the location curve of a line based one, None otherwise.

    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance

    :return: The position in internal units (feet), or None.
    :rtype: Autodesk.Revit.DB.XYZ or None
    """

    location = revit_family_instance.Location
    if isinstance(location, LocationPoint):
        return location.Point
    if isinstance(location, LocationCurve) and location.Curve is not None:
        # normalized parameter, so it works for bound curves of any type
        return location.Curve.Evaluate(0.5, True)
    return None


def get_location_data(revit_family_instance):
    """
    Extracts the placement location and orientation of a family instance and
    returns them as a populated :class:`.DataGeometryBase` instance.

    - ``translation_coord`` - x/y/z position converted to metric mm (:class:`.Point3`)
    - ``rotation_coord``    - 3 x 3 rotation matrix derived from the instance's
                              local transform (each row is a basis vector [x, y, z])

    :class:`Autodesk.Revit.DB.LocationPoint` instances report their point;
    line-based placements (``LocationCurve``) report the curve's midpoint. Any
    other location type returns *None*.

    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance

    :return: A populated location data object, or *None* if the location type
             is not a point.
    :rtype: :class:`.DataGeometryBase` or None
    """

    position = get_location_xyz(revit_family_instance)
    if position is None:
        return None

    loc_point = geometry_base.DataGeometryBase(data_type="location_point")

    # --- position (x/y/z in metric mm) ---
    loc_point.translation_coord = convert_XYZ_to_point3(position)

    # --- orientation: rows of the local-to-world rotation matrix ---
    # GetTransform() returns the full local coordinate system of the instance.
    # BasisX / BasisY / BasisZ are unit vectors in world space describing how
    # the family's local axes are oriented. Together they form the 3x3 rotation
    # matrix that can be used to reconstruct the instance's facing direction.
    #
    # Stored as the Matrix the data class declares. A plain list of lists wrote json
    # which could not be read back, since Matrix is built from a dictionary.
    transform = revit_family_instance.GetTransform()
    basis_vectors = [
        get_point_as_doubles(transform.BasisX, include_z=True),
        get_point_as_doubles(transform.BasisY, include_z=True),
        get_point_as_doubles(transform.BasisZ, include_z=True),
    ]
    loc_point.rotation_coord = Matrix(rows=3, cols=3, elements=basis_vectors)

    return loc_point


def get_location_curve_data(revit_family_instance):
    """
    Returns the location curve of a line based family instance (metric mm), or
    *None* for any other placement.

    Start and end point are taken from the curve's end points, the midpoint and
    rotation from :func:`get_location_data`. An unbound curve has no end points and
    yields *None*.

    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance

    :return: A populated curve data object, or None.
    :rtype: :class:`.DataGeometryCurve` or None
    """

    location = revit_family_instance.Location
    if not isinstance(location, LocationCurve) or location.Curve is None:
        return None
    curve = location.Curve
    if not curve.IsBound:
        return None

    base = get_location_data(revit_family_instance)
    if base is None:
        return None

    curve_d = geometry_curve.DataGeometryCurve()
    curve_d.translation_coord = base.translation_coord
    curve_d.rotation_coord = base.rotation_coord
    curve_d.start_point = convert_XYZ_to_point3(curve.GetEndPoint(0))
    curve_d.end_point = convert_XYZ_to_point3(curve.GetEndPoint(1))
    return curve_d


# ---------------------------------------------------------------------------
# Helper: room ids
# ---------------------------------------------------------------------------

def get_room_ids(doc, revit_family_instance):
    """
    Returns a list of unique room element ids that the family instance belongs to,
    resolved across all project phases.

    Lookup strategy (in order):

    1. **Phase-aware** - iterates ``doc.Phases`` and calls
       ``FamilyInstance.get_Room(phase)`` for each phase. This is the primary
       source and correctly handles items whose room assignment changes between
       construction phases.
    2. **Direct property** - ``FamilyInstance.Room`` is tried when the phase
       loop yields nothing (e.g. older family hosting types).
    3. **Point fallback** - if both of the above return nothing, the instance's
       location (the point, or the midpoint of a line based instance's curve) is
       used with ``Document.GetRoomAtPoint`` to perform a spatial lookup against
       the last project phase.

    .. note::
        Doors and windows should use ``FamilyInstance.FromRoom`` /
        ``FamilyInstance.ToRoom`` instead.  Those categories are not included
        in :data:`DEFAULT_ITEM_CATEGORIES`, so this function does not handle
        that case.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance

    :return: Unique room element ids (integers), may be empty.
    :rtype: list[int]
    """

    room_ids = []

    # --- 1. phase-aware lookup ---
    for phase in doc.Phases:
        try:
            room = revit_family_instance.get_Room(phase)
            if room is not None:
                room_id = room.Id.Value
                if room_id not in room_ids:
                    room_ids.append(room_id)
        except Exception:
            pass  # some phases may not support room lookup for this element

    # --- 2. direct Room property ---
    if not room_ids:
        try:
            room = revit_family_instance.Room
            if room is not None:
                room_id = room.Id.Value
                if room_id not in room_ids:
                    room_ids.append(room_id)
        except Exception:
            pass

    # --- 3. point-based fallback using the last phase ---
    if not room_ids:
        try:
            position = get_location_xyz(revit_family_instance)
            if position is not None:
                last_phase = doc.Phases.get_Item(doc.Phases.Size - 1)
                room = doc.GetRoomAtPoint(position, last_phase)
                if room is not None:
                    room_ids.append(room.Id.Value)
        except Exception:
            pass

    return room_ids


# ---------------------------------------------------------------------------
# Helper: level
# ---------------------------------------------------------------------------

def get_authored_level_id(revit_family_instance):
    """
    The level the MODELLER assigned to this instance, or None when it has none.

    Tried before any geometric guess, because it is an answer rather than an
    inference: the modeller stated it, it is what the Properties palette and
    every schedule show, and it is what a reader comparing an export against
    Revit will check it against.

    Three sources, in the order Revit itself resolves them:

    1. ``FamilyInstance.LevelId`` - the association a level-hosted instance has.
    2. ``FAMILY_LEVEL_PARAM`` - the "Level" parameter.
    3. ``SCHEDULE_LEVEL_PARAM`` / ``INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM`` - the
       "Schedule Level" a face-hosted or unhosted family carries instead, which
       is the only one of the three that some furniture families have.

    Each is guarded rather than tested for availability: the parameters are not
    present on every category, and an older API may not define the last id at
    all.

    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance

    :return: The level's element id, or None.
    :rtype: Autodesk.Revit.DB.ElementId
    """

    try:
        level_id = revit_family_instance.LevelId
        if level_id is not None and level_id != ElementId.InvalidElementId:
            return level_id
    except Exception:
        pass

    for parameter_name in (
        "FAMILY_LEVEL_PARAM",
        "SCHEDULE_LEVEL_PARAM",
        "INSTANCE_SCHEDULE_ONLY_LEVEL_PARAM",
    ):
        try:
            parameter_def = getattr(BuiltInParameter, parameter_name, None)
            if parameter_def is None:
                continue
            parameter = revit_family_instance.get_Parameter(parameter_def)
            if parameter is None:
                continue
            level_id = parameter.AsElementId()
            if level_id is not None and level_id != ElementId.InvalidElementId:
                return level_id
        except Exception:
            continue

    return None


def get_item_level_data(doc, revit_family_instance, levels=None):
    """
    The level an item belongs to: the authored one where there is one, the
    nearest level below its geometry otherwise.

    **Authored first, geometry only as a fallback.** The bounding box walk below
    was the only rule for a while, and it is wrong whenever a model carries
    levels the item is not on - which real models do constantly. Measured on one
    hospital job: of 15,070 items in a single linked model, 9,186 were exported
    onto a level they were not assigned to, because the file carries reference
    levels mis-elevated onto other storeys' heights and the walk picked whichever
    sorted first. The modeller's own answer was correct for every one of them,
    and was already being exported in ``instance_properties`` while the derived
    one went into ``level``.

    Geometry still answers for an item that states no level at all - a
    face-hosted family on a wall or a ceiling - which is what the walk was
    written for and the reason it stays.

    ``offset_from_level`` is measured from the solid geometry either way, so it
    keeps meaning "how far this item sits above the level it belongs to" rather
    than changing definition with the branch taken.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance
    :param levels: The project's levels in ascending order, for the geometry fallback, defaults to None (read them
        here). A caller converting many instances reads them once and passes them in.
    :type levels: list of Autodesk.Revit.DB.Level, optional

    :return: A populated data level instance.
    :rtype: :class:`.DataLevel`
    """

    level_id = get_authored_level_id(revit_family_instance)
    if level_id is None:
        return get_level_data_by_bounding_box(doc, revit_family_instance, levels)

    level_element = doc.GetElement(level_id)
    if level_element is None:
        # The id resolved to nothing - a level deleted out from under the
        # instance. Fall through rather than exporting a name for an element
        # that is not there; see get_level_data on why None must never reach
        # Element.Name.GetValue.
        return get_level_data_by_bounding_box(doc, revit_family_instance, levels)

    level_d = DataLevel()
    level_d.name = encode_utf8(Element.Name.GetValue(level_element))
    level_d.id = level_id.Value

    # Offset from the item's own geometry, matching the fallback's definition.
    # An item with no solid geometry keeps DataLevel's default rather than
    # reporting a zero offset it never measured.
    bbox = get_solids_based_bounding_box_from_family_instance(
        doc, revit_family_instance
    )
    if bbox is not None:
        level_d.offset_from_level = convert_imperial_feet_to_metric_mm(
            bbox.Min.Z - level_element.ProjectElevation
        )

    return level_d


def get_level_data_by_bounding_box(doc, revit_family_instance, levels=None):
    """
    Determines the nearest level below a family instance by comparing the lowest
    Z coordinate of its solid geometry against the ascending list of project levels.

    **The fallback, not the rule.** ``get_item_level_data`` is the entry point
    and prefers the level the modeller assigned; this answers only for an item
    that states none. Called directly it will disagree with the Properties
    palette on any model carrying levels its items are not placed on.

    Algorithm:

    1. Compute the solid-based bounding box of the instance.
    2. Take ``bbox.Min.Z`` (internal Revit feet) as the bottom of the item.
    3. Walk all levels sorted ascending by ``ProjectElevation`` and keep the
       last one whose elevation is at or below ``bbox.Min.Z``.
    4. If the item sits below every level (e.g. underground) the lowest level
       is used as a fallback.
    5. ``offset_from_level`` = ``bbox.Min.Z - level.ProjectElevation``, converted
       to metric mm.

    Returns a default empty :class:`.DataLevel` when no solid geometry or no
    levels are found in the document.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance
    :param levels: The project's levels in ascending order, defaults to None (read them here).
    :type levels: list of Autodesk.Revit.DB.Level, optional

    :return: A populated data level instance.
    :rtype: :class:`.DataLevel`
    """

    level_d = DataLevel()

    # --- step 1: bounding box from solid geometry ---
    bbox = get_solids_based_bounding_box_from_family_instance(doc, revit_family_instance)
    if bbox is None:
        return level_d  # no solid geometry - return empty default

    bbox_min_z = bbox.Min.Z  # internal Revit units (feet)

    # --- step 2: find nearest level at or below bbox bottom ---
    best_level = None
    first_level = None  # fallback when item is below all levels

    for level in get_levels_list_ascending(doc) if levels is None else levels:
        if first_level is None:
            first_level = level
        if level.ProjectElevation <= bbox_min_z:
            # keep updating - the last one still below wins
            best_level = level
        else:
            # levels are ascending; nothing further will be below bbox_min_z
            break

    # if item is below every level, use the lowest level as fallback
    if best_level is None:
        best_level = first_level

    if best_level is None:
        return level_d  # model has no levels at all

    # --- step 3: populate DataLevel ---
    level_d.name = encode_utf8(best_level.Name)
    level_d.id = best_level.Id.Value
    level_d.offset_from_level = convert_imperial_feet_to_metric_mm(
        bbox_min_z - best_level.ProjectElevation
    )

    return level_d


# ---------------------------------------------------------------------------
# Helper: footprint polygon
# ---------------------------------------------------------------------------

def get_footprint_polygons(doc, revit_family_instance):
    """
    Returns the item's footprint as the list of polygons DataItem.polygon takes,
    or an empty list when there is no solid geometry to measure.

    ORIENTED, so an instance placed at an angle keeps its angle. The world aligned
    alternative is the right answer to "what extents does this occupy" and the wrong
    one to "what shape is this": a desk rotated thirty degrees would come out as an
    upright rectangle lying across it. That cannot be corrected afterwards, since an
    axis aligned box no longer records the angle, so it has to be measured in the
    instance's own frame in the first place.

    Sub-components are included, which is where this parts company with doors and
    windows. A casework run's handles and a fixture's tap are SHARED nested
    families: separate elements, absent from their host's own geometry. Measuring
    the host alone returns the carcass, which is not the footprint of the thing on
    the schedule. A door's nested content is the opposite case - its hardware is not
    the door - which is why the flag is per caller and not a default.

    Decimal feet, via get_point_as_doubles, matching doors, rooms and the rest of
    the polygon geometry. Deliberately NOT the millimetres location_point carries:
    the two units sit side by side in one record, and the polygon is the one that
    has to line up with every other footprint.

    An empty list is an ordinary state rather than a failure, and the reason this
    returns one where to_data_door rejects the element outright. A family with no 3D
    geometry still has a location, a level and its properties, all worth exporting;
    a consumer draws it at its insertion point instead.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance

    :return: A list of polygon instances, empty when nothing could be measured.
    :rtype: list[:class:`.DataGeometryPolygon2`]
    """

    # the placement rides on the box Transform, which
    # convert_bounding_box_to_flattened_2d_points applies to the corners, so the
    # points come back world placed and rotated
    bounding_box = get_oriented_bounding_box_from_family_instance(
        revit_family_instance, Options(), include_sub_components=True
    )
    if bounding_box is None:
        return []

    flattened = convert_bounding_box_to_flattened_2d_points(bounding_box)
    if len(flattened.outer_loop) == 0:
        return []

    return [convert_xyz_in_data_geometry_polygons(doc, flattened)]


# ---------------------------------------------------------------------------
# Core populate function
# ---------------------------------------------------------------------------

def populate_data_item_object(doc, revit_family_instance, levels=None):
    """
    Returns a :class:`.DataItem` populated from a single placed family instance.

    Populated fields:

    - instance id and instance parameters
    - type name and type parameters
    - level name, level id, and offset from level
    - location point (x/y/z in mm) and rotation matrix
    - footprint polygon (oriented, in decimal feet), when the family has solids
    - phasing (created / demolished)
    - design set / option membership
    - model name

    Line-based families are included: ``location_point`` holds the curve midpoint
    and ``location_curve`` the start / end points. Returns *None* only when the
    instance has neither a point nor a curve location.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param revit_family_instance: A placed Revit family instance.
    :type revit_family_instance: Autodesk.Revit.DB.FamilyInstance
    :param levels: The project's levels in ascending order, defaults to None (read when needed).
    :type levels: list of Autodesk.Revit.DB.Level, optional

    :return: A populated data item object, or *None*.
    :rtype: :class:`.DataItem` or None
    """

    # resolve location first - point or line based; anything else has no usable location
    location_data = get_location_data(revit_family_instance)
    if location_data is None:
        return None

    data_i = dItem.DataItem()
    data_i.location_point = location_data
    # line based placements additionally carry their curve (None for point based)
    data_i.location_curve = get_location_curve_data(revit_family_instance)

    # footprint, measured in the instance's own frame so a rotated item keeps its
    # angle. Empty when the family carries no solid geometry, which is not grounds
    # for dropping the item - see get_footprint_polygons.
    data_i.polygon = get_footprint_polygons(doc, revit_family_instance)

    # rooms this item belongs to (phase-aware)
    data_i.rooms = get_room_ids(doc, revit_family_instance)

    # instance properties
    data_i.instance_properties = get_instance_properties(revit_family_instance)

    # type properties
    data_i.type_properties = get_type_properties(doc=doc, element=revit_family_instance)

    # level + offset from level
    # The level the modeller assigned, falling back to the solid geometry
    # bounding box for a family that states none - see get_item_level_data for
    # why that order and not the other.
    data_i.level = get_item_level_data(doc, revit_family_instance, levels)

    # model, phasing, design set
    data_i.revit_model = get_model_data(doc=doc)
    data_i.phasing = get_phasing_data(doc=doc, element=revit_family_instance)
    data_i.design_set_and_option = get_design_set_data(
        doc=doc, element=revit_family_instance
    )

    # super component id (populated when instance is a shared nested family)
    data_i.super_component_id = get_super_component_id(revit_family_instance)

    return data_i


# ---------------------------------------------------------------------------
# Collector
# ---------------------------------------------------------------------------

def get_all_item_data(doc, categories=None, level_ids=None):
    """
    Collects all placed :class:`Autodesk.Revit.DB.FamilyInstance` elements
    belonging to the given list of categories and returns a list of
    :class:`.DataItem` objects.

    :param doc: Current Revit model document.
    :type doc: Autodesk.Revit.DB.Document
    :param categories: List of :class:`Autodesk.Revit.DB.BuiltInCategory` values
        to collect from.  Defaults to :data:`DEFAULT_ITEM_CATEGORIES` when
        *None* is supplied.
    :type categories: list[Autodesk.Revit.DB.BuiltInCategory] or None
    :param level_ids: Only items on these levels (Revit level ids as integers) are converted, defaults to None (all
        items). An item is on the level its export reports, which is the level the modeller assigned
        (see get_authored_level_id) and, only where there is none, the one worked out from its geometry. The first
        is known before the (slow) conversion and skips it; the second can only be known after it.
    :type level_ids: list of int, optional

    :return: A list of populated data item instances.
    :rtype: list[:class:`.DataItem`]
    """

    if categories is None:
        categories = DEFAULT_ITEM_CATEGORIES

    all_item_data = []
    level_values = get_level_id_values(level_ids)
    # Read once: collecting the levels took 114 ms on a large model (three levels, many elements), and it was done for
    # every instance that states no level of its own - 3060 of 12581 there, about six minutes of an export.
    levels = list(get_levels_list_ascending(doc))

    for category in categories:
        category_filter = ElementCategoryFilter(category)
        instances = (
            FilteredElementCollector(doc)
            .OfClass(FamilyInstance)
            .WherePasses(category_filter)
        )

        for instance in instances:
            authored = None
            if level_values is not None:
                authored = get_authored_level_id(instance)
                if authored is not None and get_el_id_int(authored) not in level_values:
                    continue
            item_data = populate_data_item_object(doc, instance, levels)
            if item_data is not None:
                if level_values is not None and authored is None and item_data.level.id not in level_values:
                    # the level was worked out from the geometry, so it is only known now
                    continue
                all_item_data.append(item_data)

    return all_item_data
