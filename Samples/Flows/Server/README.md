# Flows for the RBP task server

The script library of the task server in Revit Batch Processor (`server/`). Revit 2026 onwards.

| Folder | Holds |
|---|---|
| `_tasks` | Task templates: which scripts, on which of a project's file sets |
| `_chains` | Tasks run in order on a project |
| `_examples` | An example project file. Real project files belong outside this public repository |
| `export` | NWC and IFC export |
| `gather_files` | Lists the files of a folder for later steps of a flow, from `Pre_BuildFileList.py` |
| `gather_list` | Takes the models of an RBP file list, local or cloud, for later steps of a flow |
| `family_report` | Family data report, from `TheChain/_00_ReportFamilyData` |
| `save_missing_families` | Saves out the nested families the report found missing, from `TheChain/_00_X_SavingMissingFamilies` |

A task which saves, synchronises or moves files has `"changes_models": true`, so that the server
says so before it is run. Set it on a new task which does.

The `family-library` chain runs the report and then saves the missing families. Its second step
reads the first one's output with `rbp.output_of("family-report")`.

Scripts hold no paths. They get them from the server with `import rbp`, and write into
`rbp.output_folder`, which is new for every run. A version of a script for one Revit release
goes in a folder named after it, e.g. `export/2027/export_nwc_ifc.py`.

The server needs duHast's `src` folder in its settings (`libraries`), and IronPython for
`Post_FamilyData.py` and `select_families.py`.

## All sample flows as blocks

| Folder | From | Blocks |
|---|---|---|
| `chain` | The Chain, steps 01 to 02 | select / rename / reload gathering blocks and five change blocks; chain `the-chain` |
| `models` | the single `Modify*.py`, `POST_AutoFiling.py`, `Post_CombineReports.py` | one block each |
| `add_revision`, `model_milestone`, `roommate_tasks`, `files_in` | the `Modify_*` flows | one block each |
| `roommate_export`, `roommate_sheets`, `roommate_blueprints` | the RoomMate Export, Sheets and Blueprint buttons without their windows | one block each; they read the model and push, and do not save. Their choices are project values: `roommate_entities`, `roommate_phase`, `roommate_levels`, `roommate_sheets`, `roommate_rooms_by_sheet`, `roommate_blueprints` |
| `files_out` | `Modify_FilesOut` | four blocks; chain `files-out` |
| `daily_maintenance` | `Modify_DailyModelMaintenance` | daily maintenance, family types |

Folders come from the project: each block's script or `settings.py` names the values it reads,
with defaults relative to the project's root. Rule lists (which sheets to delete, which
worksets) go into the project's `_Settings` folder; copy the examples in `_examples/_Settings`.

Not yet run against Revit: only the family report blocks have been. The others need a licensed
Revit to save or sync. Try them on copies of models first. Not carried over: the old
launchers' log and worksharing monitor marker files, the Chain's follow-up reports between
steps (run `family-report` again instead), and deleting input files after use.
