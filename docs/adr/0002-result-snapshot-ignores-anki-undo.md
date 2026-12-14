# Result snapshot ignores Anki Undo

Deleting notes from the results view runs through Anki's undoable collection operation and immediately prunes deleted notes and **Resolved groups** from the **Result snapshot** in place, but pressing Undo (`Ctrl+Z`) in Anki does not restore those pruned **Duplicate Groups** in the open dialog—users rerun the scan instead. Keeping the results view strictly a scan snapshot avoids duplicating Anki's undo semantics or half-syncing with external edits made in Browse.

## Considered Options

- **Subscribe to `operation_did_execute` / maintain a local undo stack**: Would require distinguishing our own undo from unrelated Anki undos, tracking external note edits or deletions in Browse, and re-running matching logic incrementally for restored notes. Dropped because the complexity outweighs rerunning a scan after an occasional Undo.
