# Copy to the project's `_Settings` folder and edit.
import clr
from duHast.Utilities import files_get as fileGet
from duHast.Utilities import files_io as fileIO
from duHast.Utilities import directory_io as dirIO
from duHast.Utilities import date_stamps as dateStamp
from duHast.Utilities import files_csv as fileCSV
clr.AddReference("System.Core")
clr.ImportExtensions(System.Linq)

DEFAULT_MODEL_IN_LOCATIONS = [
    ["Structure File Name", r"C:\temp\Structure\In"],
    ["Fire Dry File Name", r"C:\temp\Fire\In"],
    ["Fire Wet File Name", r"C:\temp\Fire\In"],
    ["Electrical File Name", r"C:\temp\Electrical\In"],
    ["Security File Name", r"C:\temp\Security\In"],
    ["Mechanical File Name", r"C:\temp\Mechanical\In"],
    ["Steel Fabricator Zone File Name", r"C:\temp\Structure\In"],
    ["Hydraulic File Name", r"C:\temp\Hydraulic\In"],
]
DEFAULT_NWC_LOCATIONS = [
    ["Structure File Name", r"C:\temp\NavisWorks"],
    ["Fire Dry File Name", r"C:\temp\NavisWorks"],
    ["Fire Wet File Name", r"C:\temp\NavisWorks"],
    ["Common File Name", r"C:\temp\NavisWorks"],  # all other consultants
]
NWC_FILE_NAMING = [
    ["StructureFileBeforeName", "StructureFileAfterName"],
    ["FireDryBeforeName", "FireDryAfterName"],
    ["FireWetBeforeName", "FireWetAfterName"],
    ["ElectricalFileBeforeName", "ElectricalFileAfterName"],
    ["SecurityFileBeforeName", "SecurityFileAfterName"],
    ["MechanicalFileBeforeName", "MechanicalFileAfterName"],
    ["SteelFileBeforeName", "SteelFileAfterName"],
    ["HydraulicFileBeforeName", "HydraulicFileAfterName"],
]
NWC_ST_NORTH = [[".nwc", ["StructureFileBeforeName"]]]
NWC_ST_ONE = [[".nwc", ["SteelFileBeforeName"]]]
NWC_HY = [[".nwc", ["HydraulicFileBeforeName"]]]
NWC_FPW = [[".nwc", ["FireWetBeforeName"]]]
NWC_FPD = [[".nwc", ["FireDryBeforeName"]]]
NWC_ME = [[".nwc", ["MechanicalFileBeforeName"]]]
NWC_EL = [[".nwc", ["ElectricalFileBeforeName"]]]
NWC_SE = [[".nwc", ["SecurityFileBeforeName"]]]
RVT_ST_NORTH = [[".rvt", ["StructureFileBeforeName"]]]
RVT_ST_ONE = [[".rvt", ["SteelFileBeforeName"]]]
RVT_HY = [[".rvt", ["HydraulicFileBeforeName"]]]
RVT_FPW = [[".rvt", ["FireWetBeforeName"]]]
RVT_FPD = [[".rvt", ["FireDryBeforeName"]]]
RVT_ME = [[".rvt", ["MechanicalFileBeforeName"]]]
RVT_EL = [[".rvt", ["ElectricalFileBeforeName"]]]
RVT_SE = [[".rvt", ["SecurityFileBeforeName"]]]
