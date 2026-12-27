# Copy to the project's `_Settings` folder and edit.
import clr
from duHast.Revit.Common import file_io as rFileIO
from duHast.Revit.Common import worksets as rWork
from duHast.Utilities import utility as util
from duHast.Utilities.Objects import result as res
from duHast.Utilities.files_io import get_file_name_without_ext
import Autodesk.Revit.DB as rdb
clr.AddReference('System.Core')
clr.ImportExtensions(System.Linq)

DEFAULT_WORKSETS = [
    ['Test_grids', 'Shared Levels & Grids']
]
