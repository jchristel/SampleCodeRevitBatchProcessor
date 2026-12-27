# Copy to the project's `_Settings` folder and edit.
import clr
from duHast.Revit.Common import file_io as rFileIO
from duHast.Revit.Common import worksets as rWork
from duHast.Utilities import utility as util
from duHast.Utilities.Objects import result as res
from duHast.Revit.Common import transaction as rTran
import Autodesk.Revit.DB as rdb
clr.AddReference('System.Core')
clr.ImportExtensions(System.Linq)

defaultWorksets_ = [
    ['Test_Links', 
        [
            ['Link Name','Workset Name'],
            ['Link Name','Workset Name']
        ]
    ],
    ['Test_Links', 
        [
            ['Link Name','Workset Name']
        ]
    ],
]
