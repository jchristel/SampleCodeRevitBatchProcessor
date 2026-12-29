"""
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
This module contains a number of helper functions to get the IFCExportConfig in Revit 2026.
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
"""

#
# License:
#
#
# Revit Batch Processor Sample Code
#
# BSD License
# Copyright 2026, Jan Christel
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

import clr
import System
import sys

from duHast.Revit.Exports.Utility.export_ifc_constants import get_third_party_path

from Autodesk.Revit.DB import ElementId, IFCVersion

# used in paths to get the correct dlls
REVIT_VERSION= "2026"


# -------------------------------------------- IFC EXPORT Revit 2026 -------------------------------------


def _enum_value(ifc_export_config, property_name, value_name):
    """
    Returns an enum value of the type a configuration property expects.

    Loading the exporter dlls by path gives a second copy of them next to the one Revit loaded.
    An enum imported by name can then be of the other copy and be rejected by the configuration,
    so the type is taken from the property itself.

    :param ifc_export_config: An ifc export config
    :type ifc_export_config: BIM.IFC.Export.UI.IFCExportConfiguration
    :param property_name: The name of the enum property on the config.
    :type property_name: str
    :param value_name: The name of the enum value.
    :type value_name: str
    :return: The enum value.
    """

    enum_type = ifc_export_config.GetType().GetProperty(property_name).PropertyType
    return System.Enum.Parse(enum_type, value_name)


def set_exporter_document_2026(ifc_export_config, doc):
    """
    Tells the exporter which document is being exported.

    The exporter only sets this from its own export dialogue, and needs it to turn a
    configuration into export options.

    :param ifc_export_config: An ifc export config
    :type ifc_export_config: BIM.IFC.Export.UI.IFCExportConfiguration
    :param doc: The document to be exported.
    :type doc: Autodesk.Revit.DB.Document
    """

    # the class has to come from the same copy of the dll as the configuration
    application = ifc_export_config.GetType().Assembly.GetType(
        "BIM.IFC.Export.UI.IFCCommandOverrideApplication"
    )
    application.GetProperty("TheDocument").SetValue(None, doc, None)


# ifcVersion        which ifc version (2x3 etc...)
def ifc_get_third_party_export_config_by_view_2026(ifc_version, ifc_settings):
    """
    Function returning an IFC export configuration for Revit 2026 using the open source third party IFC exporter plug in supported by AutoDesk

    This configuration allows export by view. If ifc_version is None, IFCVersion.Default will be used.

    :param ifc_version: The ifc version used for the export.
    :type ifc_version: Autodesk.Revit.DB.IFCVersion
    :return: An IFCExportConfig object.
    :rtype: BIM.IFC.Export.UI.IFCExportConfiguration
    """

    # load version specific assemblies
    ifc_third_party_folder_path_ = get_third_party_path(REVIT_VERSION)

    clr.AddReferenceToFileAndPath(ifc_third_party_folder_path_)

    # import the BIM namespace which includes
    # IFCExportConfiguration and IFCExportConfigurationMaps classes
    from BIM.IFC.Export.UI import IFCExportConfiguration

    # set up configuration
    ifc_export_config = IFCExportConfiguration.CreateDefaultConfiguration()

    if ifc_settings == None:
        ifc_export_config = _setup_config_default_values_2026(
            ifc_export_config, ifc_version, True
        )
    else:
        ifc_export_config = _setup_config_from_settings_2026(
            ifc_export_config, ifc_settings
        )

    return ifc_export_config


# ifcVersion        which ifc version (2x3 etc...)
def ifc_get_third_party_export_config_by_model_2026(ifc_version, ifc_settings):
    """
    Function returning an IFC export configuration for Revit 2026 using the open source third party IFC exporter plug in supported by AutoDesk

    This configuration allows export the entire model. If ifc_version is None, IFCVersion.Default will be used.

    :param ifc_version: The ifc version used for the export.
    :type ifc_version: Autodesk.Revit.DB.IFCVersion
    :return: An IFCExportConfig object.
    :rtype: BIM.IFC.Export.UI.IFCExportConfiguration
    """

    # load version specific assemblies
    ifc_third_party_folder_path_ = get_third_party_path(REVIT_VERSION)

    clr.AddReferenceToFileAndPath(ifc_third_party_folder_path_)

    # import the BIM namespace which includes
    # IFCExportConfiguration and IFCExportConfigurationMaps classes
    from BIM.IFC.Export.UI import IFCExportConfiguration

    # set up configuration
    ifc_export_config = IFCExportConfiguration.CreateDefaultConfiguration()
    if ifc_settings == None:
        ifc_export_config = _setup_config_default_values_2026(
            ifc_export_config, ifc_version, False
        )
    else:
        ifc_export_config = _setup_config_from_settings_2026(
            ifc_export_config, ifc_settings
        )

    return ifc_export_config


def _setup_config_from_settings_2026(ifc_export_config, ifc_settings):
    """
    Sets up an ifc config object for Revit 2026 based on settings passt in.

    :param ifc_export_config: An ifc export config object
    :type ifc_export_config: BIM.IFC.Export.UI.IFCExportConfiguration
    :param ifc_settings: The settings to be applied to the ifc export config
    :type ifc_settings: :class:`.IFCSettings`

    :return: An ifc export config
    :rtype: BIM.IFC.Export.UI.IFCExportConfiguration
    """

    ifc_export_config.Name = ifc_settings.name
    # set up IFC version
    if ifc_settings.ifc_version == "IFCBCA":
        ifc_export_config.IFCVersion = IFCVersion.IFCBCA
    elif ifc_settings.ifc_version == "IFC2x2":
        ifc_export_config.IFCVersion = IFCVersion.IFC2x2
    elif ifc_settings.ifc_version == "IFC2x3":
        ifc_export_config.IFCVersion = IFCVersion.IFC2x3
    elif ifc_settings.ifc_version == "IFCCOBIE":
        ifc_export_config.IFCVersion = IFCVersion.IFCCOBIE
    elif ifc_settings.ifc_version == "IFC2x3CV2":
        ifc_export_config.IFCVersion = IFCVersion.IFC2x3CV2
    elif ifc_settings.ifc_version == "IFC4":
        ifc_export_config.IFCVersion = IFCVersion.IFC4
    elif ifc_settings.ifc_version == "IFC2x3FM":
        ifc_export_config.IFCVersion = IFCVersion.IFC2x3FM
    elif ifc_settings.ifc_version == "IFC4RV":
        ifc_export_config.IFCVersion = IFCVersion.IFC4RV
    elif ifc_settings.ifc_version == "IFC4DTV":
        ifc_export_config.IFCVersion = IFCVersion.IFC4DTV
    elif ifc_settings.ifc_version == "IFC2x3BFM":
        ifc_export_config.IFCVersion = IFCVersion.IFC2x3BFM
    else:
        ifc_export_config.IFCVersion = IFCVersion.Default

    # ifc file type property
    if ifc_settings.ifc_file_type == "Ifc":
        ifc_export_config.IFCFileType = _enum_value(
            ifc_export_config, "IFCFileType", "Ifc"
        )

    ifc_export_config.SpaceBoundaries = ifc_settings.space_boundaries
    ifc_export_config.ActivePhaseId = ifc_settings.active_phase_id

    # revit 2024 ifc wants an element id for the active view
    view_id = ifc_settings.active_view_id
    if isinstance(ifc_settings.active_view_id, int):
        # IronPython can not pick an ElementId constructor for an int
        view_id = ElementId(System.Int64(ifc_settings.active_view_id))
    ifc_export_config.ActiveViewId = view_id

    ifc_export_config.ExportBaseQuantities = ifc_settings.export_base_quantities
    ifc_export_config.ExportCeilingGrids = ifc_settings.export_ceiling_grids
    ifc_export_config.SplitWallsAndColumns = ifc_settings.split_walls_and_columns
    ifc_export_config.VisibleElementsOfCurrentView = (
        ifc_settings.visible_elements_of_current_view
    )
    ifc_export_config.Use2DRoomBoundaryForVolume = (
        ifc_settings.use2_d_room_boundary_for_volume
    )
    ifc_export_config.UseFamilyAndTypeNameForReference = (
        ifc_settings.use_family_and_type_name_for_reference
    )
    ifc_export_config.ExportInternalRevitPropertySets = (
        ifc_settings.export_internal_revit_property_sets
    )
    ifc_export_config.ExportIFCCommonPropertySets = (
        ifc_settings.export_ifc_common_property_sets
    )
    ifc_export_config.Export2DElements = ifc_settings.export_2d_elements
    ifc_export_config.ExportPartsAsBuildingElements = (
        ifc_settings.export_parts_as_building_elements
    )
    ifc_export_config.ExportBoundingBox = ifc_settings.export_bounding_box
    ifc_export_config.ExportSolidModelRep = ifc_settings.export_solid_model_rep
    ifc_export_config.ExportSchedulesAsPsets = ifc_settings.export_schedules_as_psets
    ifc_export_config.ExportUserDefinedPsets = ifc_settings.export_user_defined_psets
    ifc_export_config.ExportUserDefinedPsetsFileName = (
        ifc_settings.export_user_defined_psets_file_name
    )

    # new in Revit 2024, appears to drive how linked files are exported...can be one big file!
    # enum options are:
    #   - DontExport,
    #   - ExportAsSeparate,
    #   - ExportSameProject,
    #   - ExportSameSite

    export_linked_files = "DontExport"
    if ifc_settings.export_linked_files:
        export_linked_files = "ExportAsSeparate"

    ifc_export_config.ExportLinkedFiles = _enum_value(
        ifc_export_config, "ExportLinkedFiles", export_linked_files
    )

    ifc_export_config.IncludeSiteElevation = ifc_settings.include_site_elevation
    ifc_export_config.UseActiveViewGeometry = ifc_settings.use_active_view_geometry
    ifc_export_config.ExportSpecificSchedules = ifc_settings.export_specific_schedules
    ifc_export_config.TessellationLevelOfDetail = (
        ifc_settings.tessellation_level_of_detail
    )
    ifc_export_config.StoreIFCGUID = ifc_settings.store_ifc_guid
    ifc_export_config.ExportRoomsInView = ifc_settings.export_rooms_in_view
    ifc_export_config.UseOnlyTriangulation = ifc_settings.use_only_triangulation
    ifc_export_config.IncludeSteelElements = ifc_settings.include_steel_elements
    ifc_export_config.COBieCompanyInfo = ifc_settings.cobie_company_info
    ifc_export_config.COBieProjectInfo = ifc_settings.cobie_project_info
    ifc_export_config.UseTypeNameOnlyForIfcType = (
        ifc_settings.use_type_name_only_for_ifc_type
    )
    ifc_export_config.UseVisibleRevitNameAsEntityName = (
        ifc_settings.use_visible_revit_name_as_entity_name
    )

    # set up site placement
    site_placement = {
        "shared": "Shared",
        "site": "Site",
        "project": "Project",
        "internal": "Internal",
        "projectInTN": "ProjectInTN",
    }.get(ifc_settings.site_placement, "InternalInTN")
    ifc_export_config.SitePlacement = _enum_value(
        ifc_export_config, "SitePlacement", site_placement
    )

    ifc_export_config.GeoRefCRSName = ifc_settings.geo_ref_crs_name
    ifc_export_config.GeoRefCRSDesc = ifc_settings.geo_ref_crs_desc
    ifc_export_config.GeoRefEPSGCode = ifc_settings.geo_ref_epsg_code
    ifc_export_config.GeoRefGeodeticDatum = ifc_settings.geo_ref_geodetic_datum
    ifc_export_config.GeoRefMapUnit = ifc_settings.geo_ref_map_unit
    ifc_export_config.ExcludeFilter = ifc_settings.exclude_filter

    return ifc_export_config


def _setup_config_default_values_2026(ifc_export_config, ifc_version, export_by_view):
    """
    Sets up an default ifc config object for Revit 2026.

    :param ifc_export_config: An ifc export config
    :type ifc_export_config: BIM.IFC.Export.UI.IFCExportConfiguration
    :param ifc_version: The Ifc version to be used for the export.
    :type ifc_version:  Autodesk.Revit.DB.IFCVersion
    :param export_by_view: True export by view, False export by model.
    :type export_by_view: bool

    :return: An ifc export config
    :rtype: BIM.IFC.Export.UI.IFCExportConfiguration
    """

    ifc_export_config.Name = "DefaultIFCByModelSetup"

    # set up IFC version
    if ifc_version is None or ifc_version == "":
        ifc_export_config.IFCVersion = IFCVersion.Default
    else:
        ifc_export_config.IFCVersion = ifc_version

    ifc_export_config.SpaceBoundaries = 1
    ifc_export_config.ActivePhaseId = ElementId.InvalidElementId.Value
    ifc_export_config.ExportBaseQuantities = True
    ifc_export_config.SplitWallsAndColumns = True
    ifc_export_config.VisibleElementsOfCurrentView = export_by_view  # by model
    ifc_export_config.Use2DRoomBoundaryForVolume = False
    ifc_export_config.UseFamilyAndTypeNameForReference = True
    ifc_export_config.ExportInternalRevitPropertySets = True
    ifc_export_config.ExportIFCCommonPropertySets = True
    ifc_export_config.Export2DElements = False
    ifc_export_config.ExportPartsAsBuildingElements = True
    ifc_export_config.ExportBoundingBox = False
    ifc_export_config.ExportSolidModelRep = False
    ifc_export_config.ExportSchedulesAsPsets = False
    ifc_export_config.ExportUserDefinedPsets = False
    ifc_export_config.ExportUserDefinedPsetsFileName = ""

    # new in Revit 2024, appears to drive how linked files are exported...can be one big file!
    # enum options are:
    #   - DontExport,
    #   - ExportAsSeparate,
    #   - ExportSameProject,
    #   - ExportSameSite

    ifc_export_config.ExportLinkedFiles = _enum_value(
        ifc_export_config, "ExportLinkedFiles", "DontExport"
    )

    ifc_export_config.IncludeSiteElevation = True
    ifc_export_config.UseActiveViewGeometry = False  # by model
    ifc_export_config.ExportSpecificSchedules = False
    ifc_export_config.TessellationLevelOfDetail = 0
    ifc_export_config.StoreIFCGUID = True
    ifc_export_config.ExportRoomsInView = (
        export_by_view  # might not work in 3D views if volumes are not computed???
    )
    ifc_export_config.UseOnlyTriangulation = False
    ifc_export_config.IncludeSteelElements = True
    ifc_export_config.COBieCompanyInfo = "Company Name"
    ifc_export_config.COBieProjectInfo = "Project Info"
    return ifc_export_config
