# Advanced Duplicate Finder

Finds notes with overlapping field values across an Anki profile so users can inspect, tag, or intentionally suppress them.

## Language

**Note-pair overlap**:
Two distinct notes in an Anki profile that share a normalized field value, identified symmetrically as a pair regardless of which fields or values match.
_Avoid_: duplicate pair, collision

**Profile session**:
The active period while an Anki profile remains open, ending when the profile closes, switches, or Anki restarts.
_Avoid_: dialog session, window session

**Permanent ignore**:
A suppression of a **Note-pair overlap** that is saved for the current Anki profile and persists across restarts.
_Avoid_: saved ignore, disk ignore

**Session ignore**:
A suppression of a **Note-pair overlap** that lasts only for the current **Profile session** and is never saved to disk.
_Avoid_: temporary ignore, dialog ignore, in-memory ignore
