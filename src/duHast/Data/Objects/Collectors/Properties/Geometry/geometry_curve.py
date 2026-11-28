"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
This module contains the data class describing the location curve of a line based family instance.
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

import json

from duHast.Data.Objects.Collectors.Properties.Geometry import geometry_base
from duHast.Data.Objects.Collectors.Properties.data_property_names import (
    DataPropertyNames,
)
from duHast.Geometry.point_3 import Point3


class DataGeometryCurve(geometry_base.DataGeometryBase):

    data_type = "location_curve"

    def __init__(self, j=None, **kwargs):
        """
        Class constructor.

        Location of a line based family instance: the midpoint (translation_coord) and
        orientation (rotation_coord) inherited from the base class, plus the end points
        of the location curve. All points are metric mm, matching location_point.

        :param j: A json formatted dictionary of this class, defaults to None
        :type j: dict, optional
        """

        super(DataGeometryCurve, self).__init__(
            data_type=DataGeometryCurve.data_type, j=j, **kwargs
        )

        self.start_point = Point3(0.0, 0.0, 0.0)
        self.end_point = Point3(0.0, 0.0, 0.0)

        if j is not None:
            json_var = json.loads(j) if isinstance(j, str) else j
            try:
                start = json_var.get(DataPropertyNames.START_POINT, None)
                if start is not None:
                    self.start_point = self._translation_from_json(start)
                end = json_var.get(DataPropertyNames.END_POINT, None)
                if end is not None:
                    self.end_point = self._translation_from_json(end)
            except Exception as e:
                raise type(e)(
                    "Node {} failed to initialise with: {}".format(self.data_type, e)
                )

    def __eq__(self, other):
        if not isinstance(other, DataGeometryCurve):
            return NotImplemented
        return (
            super(DataGeometryCurve, self).__eq__(other) is True
            and self.start_point == other.start_point
            and self.end_point == other.end_point
        )

    def __ne__(self, other):
        return not self.__eq__(other)

    def __hash__(self):
        return hash(
            (
                self.translation_coord,
                self.rotation_coord,
                self.start_point,
                self.end_point,
            )
        )
