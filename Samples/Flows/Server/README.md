# Flows for the RBP task server

The script library of the task server in Revit Batch Processor (`server/`). Revit 2026 onwards.

| Folder | Holds |
|---|---|
| `_tasks` | Task templates: which scripts, on which of a project's file sets |
| `_chains` | Tasks run in order on a project |
| `_examples` | An example project file. Real project files belong outside this public repository |
| `export` | NWC and IFC export |
| `gather_files` | Lists the files of a folder for later steps of a flow, from `Pre_BuildFileList.py` |
| `family_report` | Family data report, from `TheChain/_00_ReportFamilyData` |
| `save_missing_families` | Saves out the nested families the report found missing, from `TheChain/_00_X_SavingMissingFamilies` |

The `family-library` chain runs the report and then saves the missing families. Its second step
reads the first one's output with `rbp.output_of("family-report")`.

Scripts hold no paths. They get them from the server with `import rbp`, and write into
`rbp.output_folder`, which is new for every run. A version of a script for one Revit release
goes in a folder named after it, e.g. `export/2027/export_nwc_ifc.py`.

The server needs duHast's `src` folder in its settings (`libraries`), and IronPython for
`Post_FamilyData.py` and `select_families.py`.
