'''
Exports 3D views to IFC and NWC, and the whole model to NWC, into the run's output folder.

Project values (all optional) name the views by the start of their names:

- ifc_view_prefix: views for the third party IFC exporter, default NWCP
- ifc_default_view_prefix: views for the built in IFC exporter, default NWCS
- nwc_view_prefix: views exported to NWC, default NWCS

The model is not saved. Open it with all worksets, so that everything is exported.
'''

import os

import clr
import System

clr.AddReference("RevitAPI")
clr.AddReference("RevitAPIUI")
clr.AddReference("System.Core")
clr.ImportExtensions(System.Linq)

import Autodesk.Revit.DB as rdb

import rbp
import revit_script_util

from duHast.Utilities.Objects import result as res
from duHast.Revit.Exports import export_navis as rExNavis
from duHast.Revit.Exports import export_ifc as rExIFC
from duHast.Revit.Exports.Utility import (
    ifc_export_coordinates,
    ifc_export_space_boundaries,
)

DOC = revit_script_util.GetScriptDocument()
MODEL_NAME = os.path.splitext(os.path.basename(revit_script_util.GetRevitFilePath()))[0]


def output(message):
    revit_script_util.Output(str(message))


def ifc_views():
    options = rExIFC.ifc_get_third_party_export_config_by_view(DOC, rdb.IFCVersion.IFC2x3)
    return rExIFC.export_3d_views_to_ifc(
        DOC,
        rbp.value("ifc_view_prefix", "NWCP"),
        options,
        rbp.output_folder,
        ifc_export_coordinates.IFCCoords.project_base_point,
    )


def ifc_views_default():
    options = rExIFC.ifc_get_export_config_by_view(
        rdb.IFCVersion.IFC2x3,
        ifc_export_space_boundaries.IFCSpaceBoundaries.no_boundaries,
    )
    return rExIFC.export_3d_views_to_ifc_default(
        DOC, rbp.value("ifc_default_view_prefix", "NWCS"), options, rbp.output_folder
    )


def nwc_model():
    options = rExNavis.setup_nwc_custom_export_option(
        False, True, False, True, False, False, True, False
    )
    return rExNavis.export_model_to_nwc(DOC, options, rbp.output_folder, MODEL_NAME + ".nwc")


def nwc_views():
    options = rExNavis.setup_nwc_default_export_option_shared_by_view()
    return rExNavis.export_3d_views_to_nwc(
        DOC, rbp.value("nwc_view_prefix", "NWCS"), options, rbp.output_folder
    )


failed = []
for number, export in enumerate((ifc_views, ifc_views_default, nwc_model, nwc_views), 1):
    try:
        status = export()
    except Exception as e:
        status = res.Result()
        status.update_sep(False, "Failed with exception: {}".format(e))
    output("{} :: [{}]".format(status.message, status.status))
    if not status.status:
        failed.append(export.__name__)
    output("Exports: {} of 4".format(number))

# every export is attempted before the server is told that any failed
if failed:
    raise Exception("Export failed: " + ", ".join(failed))
