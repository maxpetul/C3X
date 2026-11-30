# @runtime Jython
#@category Recovery

# Run with the destination program active. Select the source explicitly.
# Civ-only mode uses header names, not categories; library types can share /.
# Missing dependencies may be imported, but existing out-of-scope types are kept.
import re

from ghidra.app.services import ProgramManager
from ghidra.program.model.data import DataTypeConflictHandler

dst = currentProgram
if dst is None:
    raise Exception("Open the destination program first.")

pm = state.getTool().getService(ProgramManager)
sources = [p for p in pm.getAllOpenPrograms() if p != dst]
if not sources:
    raise Exception("Open the source and destination in the same CodeBrowser.")

# Project paths disambiguate programs with identical executable names.
source_labels = [p.getDomainFile().getPathname() for p in sources]
choice = askChoice("Source program", "Copy types INTO %s FROM:" %
                   dst.getDomainFile().getPathname(), source_labels, source_labels[0])
src = sources[source_labels.index(choice)]

civ_mode = "Civ types named in Civ3Conquests.h"
all_mode = "All types (including Windows/library types)"
mode = askChoice("Types to copy", "Scope:", [civ_mode, all_mode], civ_mode)
civ_names = None
if mode == civ_mode:
    header = askFile("Select Civ3Conquests.h", "Open")
    with open(header.getAbsolutePath(), "r") as f:
        text = f.read()
    # Strip comments before finding tagged declarations and forward declarations.
    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.S)
    civ_names = set(re.findall(
        r"^\s*(?:typedef\s+)?(?:struct|union|enum)\s+(\w+)", text, re.M))
    # Older imports stripped these prefixes from the original header's names.
    civ_names = set(n[7:] if n.startswith("struct_") else
                    n[6:] if n.startswith("class_") else n for n in civ_names)
    if not civ_names:
        raise Exception("No Civ type names found in the selected header.")

srcDTM = src.getDataTypeManager()
dstDTM = dst.getDataTypeManager()
selected = [dt for dt in srcDTM.getAllDataTypes()
            if civ_names is None or dt.getName() in civ_names]
selected_paths = set(dt.getPathName() for dt in selected)
if not selected:
    raise Exception("No source types match the selected scope.")


class ScopedReplaceHandler(DataTypeConflictHandler):
    def resolveConflict(self, added, existing):
        if added.getPathName() in selected_paths:
            return DataTypeConflictHandler.ConflictResult.REPLACE_EXISTING
        return DataTypeConflictHandler.ConflictResult.USE_EXISTING

    def shouldUpdate(self, source, local):
        return source.getPathName() in selected_paths

    def getSubsequentHandler(self):
        return self


print("Source:      %s" % src.getDomainFile().getPathname())
print("Destination: %s" % dst.getDomainFile().getPathname())
print("Scope:       %s (%d source types)" % (mode, len(selected)))

handler = ScopedReplaceHandler()
tx = dstDTM.startTransaction("Copy selected data types from %s" % src.getName())
commit = False
count = 0
failed = 0
try:
    for dt in selected:
        monitor.checkCancelled()
        monitor.setMessage("Copying " + dt.getPathName())
        try:
            dstDTM.addDataType(dt, handler)
            count += 1
        except Exception as e:
            failed += 1
            print("Failed %s: %s" % (dt.getPathName(), e))
    commit = True
finally:
    # Cancellation or an unexpected failure rolls back the entire copy.
    dstDTM.endTransaction(tx, commit)

print("Copied/resolved: %d; failed: %d" % (count, failed))
print("Done.")
