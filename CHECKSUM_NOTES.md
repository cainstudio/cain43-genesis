# Checksum notes

Checked 16 December 2026 at commit `34b6b26`, as part of an internal check of every checksum list in the public CAIN-42 repositories.

Some checksum lists here name files that are not in this repository, or whose contents differ from the listed checksum. The lists and the files have been left exactly as they were. This note only records the differences.

| | Entries |
|---|---:|
| Entries in all checksum lists | 323 |
| Present here, but different from the listed checksum | 0 |
| Not in this repository; identical copy in another public CAIN-42 repository | 8 |
| Not in any public CAIN-42 repository | 4 |

## Listed files that are not here

Entries with no public copy: 4. Found in the project's private archive: 0. Not found there either: 4. Outside readers cannot check the private archive.

Some lists name withheld source code on purpose, so that its checksum is on record. Others name files that were never uploaded. The lists do not always say which, so this note does not guess.

| List | Copy in another public repository | No public copy |
|---|---:|---:|
| `CAIN43_REPRODUCTION_PACKAGE/PAYLOAD_MANIFEST.json` | 8 | 4 |

Every entry, with its full checksum and the location of any public copy, is in [`CHECKSUM_GAPS.csv`](CHECKSUM_GAPS.csv).

## Limits of this check

It compares checksums only. It does not test whether any result is correct, and archives such as `.zip` files were not opened. The private archive was searched by file name, so a renamed copy could have been missed. It was run by the project itself and is not an external review.
