"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Revit solids helper functions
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

from collections import namedtuple

from Autodesk.Revit.DB import BoundingBoxXYZ, ElementId, Options, Solid, XYZ

from duHast.Revit.Common.Geometry.geometry import merge_bounding_box_xyz, get_faces_sorted_by_area_from_solid, get_unique_horizontal_faces, convert_edge_arrays_into_list_of_points,flatten_xyz_point_list_of_lists,get_signed_polygon_area,build_loops_dictionary
from duHast.Data.Objects.Collectors.Properties.Geometry import geometry_polygon_2 as dGeometryPoly


def _solids_from_geometry_instances(geometry_element, solids=None):
    """
    Collects solids out of the GeometryInstances in a geometry element.

    An IN PLACE family is a FamilyInstance, and its geometry element holds a
    GeometryInstance rather than solids sitting at the top level - so a walk that
    only looks at the top level finds nothing at all for one. That is why
    `get_2d_points_from_solid` used to carry "Does not work with in place
    elements" in its docstring, and a todo in its body.

    GetInstanceGeometry and deliberately not GetSymbolGeometry: the symbol
    version is the family as authored, before its host cuts it, and measures
    larger than the object actually in the model. Same reasoning as
    `get_solids_from_geometry` below, which this deliberately does NOT reuse -
    see the caller for why.

    :param geometry_element: The geometry element to walk.
    :type geometry_element: Autodesk.Revit.DB.GeometryElement
    :param solids: Accumulator, used when recursing.
    :type solids: list

    :return: A list of solids.
    :rtype: list of Autodesk.Revit.DB.Solid
    """

    if solids is None:
        solids = []

    for geometry_obj in geometry_element:
        if geometry_obj is None:
            continue
        if type(geometry_obj) is Solid:
            solids.append(geometry_obj)
            continue
        get_instance_geometry = getattr(geometry_obj, "GetInstanceGeometry", None)
        if get_instance_geometry is None:
            continue  # a curve, a line, a mesh - nothing with a volume
        instance_geometry = get_instance_geometry()
        if instance_geometry is not None:
            _solids_from_geometry_instances(instance_geometry, solids)

    return solids


def get_2d_points_from_solid(element):
    """
    Returns a list of lists of data geometry instances representing the flattened (2D geometry) of the Element
    List of Lists because an element can be made up of multiple solids. Each nested list represents one element solid.

    Handles in place elements, see `_solids_from_geometry_instances`.

    :param element: A revit element instance.
    :type element: Autodesk.Revit.DB.Element

    :return: A list of data geometry instances.
    :rtype: list of :class:`.DataGeometry`
    """

    all_element_points = []
    # get geometry from element
    opt = Options()
    fr1_geom = element.get_Geometry(opt)
    solids = []
    # check geometry for Solid elements
    for item in fr1_geom:
        if type(item) is Solid:
            solids.append(item)

    # Nothing at the top level: this is an in place family, whose solids sit
    # inside a GeometryInstance. Descending is what stops one being dropped
    # silently by every caller of this function - a ceiling that produces no
    # points is dropped from the export entirely, and downstream it is then
    # indistinguishable from one nobody modelled.
    #
    # ONLY when the top level found nothing, which makes this change provably
    # inert for every element that already works. Always merging both walks
    # would alter the solid list for elements exporting fine today, and this
    # function feeds ceilings AND floors, so a regression here would land in two
    # entities at once with nothing to catch it. The two populations are
    # disjoint anyway: a system-family ceiling has top-level solids and no
    # instance geometry, an in place one has only instance geometry.
    #
    # `get_solids_from_geometry` below does the same recursion and is NOT reused
    # here on purpose. It also filters on `Volume > 0` and on
    # `Id == InvalidElementId`, and it has only ever been called on family
    # instances - neither guard has been tested against a plain Ceiling or
    # Floor, so reusing it would put an unmeasured filter in front of the
    # population that currently works.
    if not solids:
        solids = _solids_from_geometry_instances(fr1_geom)

    # process solids to points
    # in place families may have more then one solid
    for s in solids:
        points_per_solid = convert_solid_to_flattened_2d_points(s)
        if len(points_per_solid) > 0:
            for points_lists in points_per_solid:
                all_element_points.append(points_lists)
    return all_element_points


def get_solids_from_geometry(geometry_element, solids=None, include_solids_without_id=False):
    """
    Collects the solids out of a geometry element, recursing into geometry instances.

    Solids only: a geometry element also holds curves (a door family's plan swing
    arc, for instance), and including those in a bounding box measures the
    annotation rather than the object.

    :param geometry_element: The geometry element to walk.
    :type geometry_element: Autodesk.Revit.DB.GeometryElement
    :param solids: Accumulator, used when recursing.
    :type solids: list
    :param include_solids_without_id: Whether to keep a solid whose Id is the invalid element id, defaults to False.

        Off by default so every existing caller measures exactly what it always has. The solids of a curtain wall
        panel all carry that id (measured on a real model: 17 of 17), so a panel measures as having no geometry
        unless this is True. Why such a solid was skipped at all is not recorded, which is why it is a choice the
        caller makes and not a change of behaviour.
    :type include_solids_without_id: bool

    :return: A list of solids with a volume greater than zero.
    :rtype: list of Autodesk.Revit.DB.Solid
    """

    if solids is None:
        solids = []

    for geometry_obj in geometry_element:
        if geometry_obj is None:
            continue

        # a solid sitting directly in the element
        if isinstance(geometry_obj, Solid):
            if (
                not include_solids_without_id
                and geometry_obj.Id == ElementId.InvalidElementId.Value
            ):
                continue
            if geometry_obj.Volume > 0:
                solids.append(geometry_obj)
            continue

        # a geometry instance: recurse into its placed geometry. Deliberately
        # GetInstanceGeometry and not GetSymbolGeometry - the symbol version is
        # the family as authored, before its host cuts it, which measures larger
        # than the object actually in the model.
        get_instance_geometry = getattr(geometry_obj, "GetInstanceGeometry", None)
        if get_instance_geometry is None:
            continue  # a curve, a line, a mesh - nothing with a volume
        instance_geometry = get_instance_geometry()
        if instance_geometry is not None:
            get_solids_from_geometry(
                instance_geometry, solids, include_solids_without_id
            )

    return solids


def get_solid_bounding_box(solid):
    """
    Returns the solid's bounding box in WORLD coordinates, axis aligned to the
    model's axes.

    Axis aligned by design, not by accident: the returned box carries an
    identity transform and its Min/Max are world coordinates, which is what
    callers comparing, merging or filtering by extents want. A solid placed at
    an angle therefore yields a box LARGER than the solid - that is the correct
    answer to "what world extents does this occupy", and the wrong one for
    "what shape is this". For the latter use
    get_oriented_bounding_box_from_family_instance, which keeps the rotation on
    the box transform.

    All EIGHT corners of the solid's own box are transformed before the world
    extents are taken. Transforming only Min and Max is not enough: they are
    opposite corners of an oriented box, so once it is rotated they are no
    longer the axis aligned extremes. That yields a box which is neither the
    oriented box nor its correct hull - too small in general, and past ninety
    degrees of rotation inverted, with the transformed "min" exceeding the
    transformed "max".

    :param solid: The solid to get the bounding box from.
    :type solid: Autodesk.Revit.DB.Solid

    :return: The world axis aligned bounding box of the solid.
    :rtype: Autodesk.Revit.DB.BoundingBoxXYZ
    """

    # get the solids bounding box
    solid_bounding_box = solid.GetBoundingBox()

    minimum = solid_bounding_box.Min
    maximum = solid_bounding_box.Max

    # the box is expressed in the solid's own coordinate system,
    # which is different from the family instance transform!
    transform = solid_bounding_box.Transform

    corners = []
    for x in (minimum.X, maximum.X):
        for y in (minimum.Y, maximum.Y):
            for z in (minimum.Z, maximum.Z):
                corners.append(transform.OfPoint(XYZ(x, y, z)))

    solid_transform_bb = BoundingBoxXYZ()
    solid_transform_bb.Min = XYZ(
        min(point.X for point in corners),
        min(point.Y for point in corners),
        min(point.Z for point in corners),
    )
    solid_transform_bb.Max = XYZ(
        max(point.X for point in corners),
        max(point.Y for point in corners),
        max(point.Z for point in corners),
    )

    return solid_transform_bb


def get_bounding_box_from_family_geometry(geometry_element):
    """
    Returns a WORLD axis aligned bounding box covering the family's SOLIDS only.

    Two things make this different from the family instance bounding box
    (Element.get_BoundingBox), and they are different kinds of difference:

    - Content. Only solids are measured. Curves and symbolic geometry - a door
      family's plan swing arc, say - are ignored, so this is tighter than
      Revit's own box on any family that draws them.
    - Orientation. This is NOT tighter. Like Revit's box it is aligned to the
      model axes, so a family placed at an angle yields a box larger than the
      family, and the rotation is not recoverable from the result. Where that
      matters use get_oriented_bounding_box_from_family_instance.

    :param geometry_element: The geometry element of a family instance.
    :type geometry_element: Autodesk.Revit.DB.GeometryElement

    :return: The world axis aligned bounding box of the family's solids, or
        None when it holds no solids.
    :rtype: Autodesk.Revit.DB.BoundingBoxXYZ
    """

    merged_result = None
    for solid in get_solids_from_geometry(geometry_element):
        merged_result = merge_bounding_box_xyz(
            merged_result, get_solid_bounding_box(solid)
        )

    # return the merged bounding box
    return merged_result


def _get_family_instance_solids(
    family_instance,
    options,
    include_sub_components,
    visited=None,
    include_solids_without_id=False,
):
    """
    Collects the solids of a family instance, optionally reaching into its shared
    nested sub-components.

    A SHARED nested family is a separate element and does not appear in its host's
    geometry at all, so solids gathered from the host alone stop at the carcass: a
    casework run measures without its handles, a fixture without its tap. Walking
    GetSubComponentIds is the only way to reach them. A non shared nested family is
    already inside the host geometry as a GeometryInstance, so nothing here can
    double count it.

    Recursive, because a sub-component can itself nest, and guarded by a set of ids
    already measured so a containment tree that somehow refers back to itself cannot
    loop forever.

    :param family_instance: The family instance to collect solids from.
    :type family_instance: Autodesk.Revit.DB.FamilyInstance
    :param options: Geometry options.
    :type options: Autodesk.Revit.DB.Options
    :param include_sub_components: Whether to walk shared nested sub-components.
    :type include_sub_components: bool
    :param visited: Accumulator of element ids already measured, used when recursing.
    :type visited: set
    :param include_solids_without_id: Passed to get_solids_from_geometry, defaults to False.
    :type include_solids_without_id: bool

    :return: A list of solids, empty when nothing measurable was found.
    :rtype: list of Autodesk.Revit.DB.Solid
    """

    solids = []

    geometry_element = family_instance.get_Geometry(options)
    if geometry_element is not None:
        get_solids_from_geometry(geometry_element, solids, include_solids_without_id)

    if not include_sub_components:
        return solids

    if visited is None:
        visited = set()
    visited.add(family_instance.Id.Value)

    try:
        sub_element_ids = family_instance.GetSubComponentIds()
    except Exception:
        # not every family category offers GetSubComponentIds, tags among them
        return solids

    if sub_element_ids is None:
        return solids

    # taken off the instance rather than passed in, so doors and windows keep calling
    # this with the two arguments they always have
    document = family_instance.Document

    for sub_element_id in sub_element_ids:
        if sub_element_id.Value in visited:
            continue
        sub_element = document.GetElement(sub_element_id)
        if sub_element is None:
            continue
        solids.extend(
            _get_family_instance_solids(
                sub_element,
                options,
                include_sub_components,
                visited,
                include_solids_without_id,
            )
        )

    return solids


def get_oriented_bounding_box_from_family_instance(
    family_instance,
    options=None,
    include_sub_components=False,
    include_solids_without_id=False,
):
    """
    Returns a bounding box of a family instance's solids that KEEPS the
    instance's rotation, by measuring it in the instance's own coordinate system
    and carrying the placement on the box transform.

    The axis aligned alternative cannot be un-rotated afterwards: an axis
    aligned box of a rotated object no longer records the angle, and recovering
    it would mean solving for two extents and a rotation from two measurements -
    degenerate at forty five degrees. An object placed at an angle has to be
    measured in its own frame in the first place.

    To read the footprint back, transform the corners built from Min/Max by the
    box's Transform. Anything that only wants world extents should keep using
    get_bounding_box_from_family_geometry instead.

    :param family_instance: The family instance to measure.
    :type family_instance: Autodesk.Revit.DB.FamilyInstance
    :param options: Geometry options; a default Options() is used when omitted.
    :type options: Autodesk.Revit.DB.Options
    :param include_sub_components: Whether to measure the instance's shared nested
        sub-components as well as the instance itself.

        Defaults to False, and the default is the point: a door's sub-components
        are its leaf, panels and hardware, and doors nest heavily - 113 of 205 on
        one measured facade file, 58 of them a single handle family. Merging those
        in would grow every door and window footprint already in production to
        swallow its hardware, and the wider value would look every bit as plausible
        as the correct one. So this is a parameter rather than a change of
        behaviour: doors and windows keep measuring exactly what they always have.

        Opt in where the nested content IS the object being measured, as a casework
        run's carcass is.
    :type include_sub_components: bool
    :param include_solids_without_id: Whether to measure solids whose Id is the invalid element id,
        defaults to False. A curtain wall panel's solids all have it, so a panel is measured only
        when this is True (see get_solids_from_geometry).
    :type include_solids_without_id: bool

    :return: A bounding box in the instance's coordinate system, with its
        Transform set to the instance transform, or None when the instance has
        no solid geometry.
    :rtype: Autodesk.Revit.DB.BoundingBoxXYZ
    """

    solids = _get_family_instance_solids(
        family_instance,
        options if options is not None else Options(),
        include_sub_components,
        include_solids_without_id=include_solids_without_id,
    )
    if len(solids) == 0:
        # a real state rather than a failure: some families carry no 3D geometry
        return None

    transform = family_instance.GetTransform()
    # world -> instance local, so the extents below are measured along the
    # instance's own axes rather than the model's
    inverse = transform.Inverse

    minimum_x = minimum_y = minimum_z = None
    maximum_x = maximum_y = maximum_z = None

    for solid in solids:
        for edge in solid.Edges:
            for point in edge.Tessellate():
                local = inverse.OfPoint(point)
                if minimum_x is None:
                    minimum_x = maximum_x = local.X
                    minimum_y = maximum_y = local.Y
                    minimum_z = maximum_z = local.Z
                    continue
                if local.X < minimum_x:
                    minimum_x = local.X
                if local.X > maximum_x:
                    maximum_x = local.X
                if local.Y < minimum_y:
                    minimum_y = local.Y
                if local.Y > maximum_y:
                    maximum_y = local.Y
                if local.Z < minimum_z:
                    minimum_z = local.Z
                if local.Z > maximum_z:
                    maximum_z = local.Z

    if minimum_x is None:
        return None

    oriented_bounding_box = BoundingBoxXYZ()
    oriented_bounding_box.Transform = transform
    oriented_bounding_box.Min = XYZ(minimum_x, minimum_y, minimum_z)
    oriented_bounding_box.Max = XYZ(maximum_x, maximum_y, maximum_z)

    return oriented_bounding_box


def convert_solid_to_flattened_2d_points(solid):
    """
    Converts a solid into a 2D polygon by projecting it onto a plane.( Removes Z values...)
    First nested list is the outer loop, any other following lists describe holes within the area of the polygon defined be points in first list.
    Arcs, circles will be tessellated to polygons.
    :param solid: A solid.
    :type solid: Autodesk.Revit.DB.Solid
    :return: A list of data geometry instances.
    :rtype: list of :class:`.DataGeometryPolygon`
    """

    """
    sample for a sold with multiple sketches:
    [
        [
            [external poly line],[hole],[hole]
        ],
        [
            [external poly line] # without any holes
        ]
    ]
    sort faces into groups by volume:
    This may be required because a solid can be made up of multiple volumes (extrusion, sweeps etc)
    Turns out a solid returns a single face for multiple sketches. In order to work out whether these are multiple non overlapping polygons I will need to check
    whether a point from one polygon is within the other if so it may represents a hole or an island within a hole...to avoid misreading an island for a whole I will need to sort the faces by area
    and check from largest down to smallest.
    Also poly lines send back will always only represent: first list: exterior boundary as polygon any follow list is a hole within the polygon. Any islands in those holes will get their own top level representation
    i.e. no further list nesting!
    Within the faces groups: identify faces which are horizontal: its normal is facing up or down
    select the face with the lower Z coordinates and
    group all edges of the above face which form a closed loop (first loop of edges to describe the extend of that face, any secondary loops define holes in face)
    - > sort all edges by their connections (need to be connected by a point) so they describe a loop <- seems to be ok as revit provides them
    extract points of edges
    """

    ceilingGeos = []
    # sort faces by size
    sortedBySizeFaces = get_faces_sorted_by_area_from_solid(solid)
    # get all faces which are horizontal only
    horizontalFaces = get_unique_horizontal_faces(sortedBySizeFaces)
    # loop of all horizontal faces and extract loops
    for hf in horizontalFaces:
        edgeLoops = convert_edge_arrays_into_list_of_points(hf.EdgeLoops)
        # convert in UV coordinates
        edgeLoopsFlattened = flatten_xyz_point_list_of_lists(edgeLoops)
        # set up a named tuple to store data in it
        uvLoops = []
        uvLoop = namedtuple("uvLoop", "loop area id threeDPoly")
        counter = 0
        for edgeLoopFlat in edgeLoopsFlattened:
            areaLoop = get_signed_polygon_area(edgeLoopFlat)
            uvTuple = uvLoop(edgeLoopFlat, abs(areaLoop), counter, edgeLoops[counter])
            uvLoops.append(uvTuple)
            counter += 1
        uvLoops = sorted(uvLoops, key=lambda x: x.area, reverse=True)
        # sort loops into exterior and hole loops
        loopDic = build_loops_dictionary(uvLoops)
        for key in loopDic:
            dataGeometry = dGeometryPoly.DataGeometryPolygon2()
            keyList = []
            # find matching loop by id
            for x in uvLoops:
                if x.id == key:
                    keyList = x
                    break
            dataGeometry.outer_loop = keyList.threeDPoly
            if len(loopDic[key]) > 0:
                for hole in loopDic[key]:
                    dataGeometry.inner_loops.append(hole.threeDPoly)
            else:
                dataGeometry.inner_loops = []
            ceilingGeos.append(dataGeometry)
    return ceilingGeos