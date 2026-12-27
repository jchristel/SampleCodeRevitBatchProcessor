# Flows for the RBP task server

The script library of the task server in Revit Batch Processor (`server/`). Revit 2026 onwards.

| Folder | Holds |
|---|---|
| `_tasks` | Task templates: which scripts, on which of a project's file sets |
| `_examples` | An example project file. Real project files belong outside this public repository |
| `export` | NWC and IFC export |
| `family_report` | Family data report, from `TheChain/_00_ReportFamilyData` |

Scripts hold no paths. They get them from the server with `import rbp`, and write into
`rbp.output_folder`, which is new for every run. A version of a script for one Revit release
goes in a folder named after it, e.g. `export/2027/export_nwc_ifc.py`.

The server needs duHast's `src` folder in its settings (`libraries`), and IronPython for
`Post_FamilyData.py` and `select_families.py`.
