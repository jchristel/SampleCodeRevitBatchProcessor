# Copy to the project's `_Settings` folder and edit.
import clr
from duHast.Utilities import files_io as fileIO
from duHast.Utilities.Objects import result as res
from duHast.Revit.SharedParameters import shared_parameter_add as paraAdd
import Autodesk.Revit.DB as rdb
clr.AddReference('System.Core')
clr.ImportExtensions(System.Linq)

LIST_OF_PARAMETERS = [
    ['ParameterOne','Exported Parameters',rdb.ParameterType.Length, True, [rdb.BuiltInCategory.OST_Ceilings], rdb.BuiltInParameterGroup.PG_GEOMETRY, True],
    ['ParameterTwo','Exported Parameters',rdb.ParameterType.YesNo, True, [rdb.BuiltInCategory.OST_Windows,rdb.BuiltInCategory.OST_CurtainWallPanels, rdb.BuiltInCategory.OST_Walls], rdb.BuiltInParameterGroup.PG_IDENTITY_DATA, True],
    ['ParameterThree','Exported Parameters',rdb.ParameterType.Text, True, [rdb.BuiltInCategory.OST_Rooms], rdb.BuiltInParameterGroup.PG_IDENTITY_DATA, True]
]
