# Files guide

[Documentation home](README.md) | [Manager guide](MANAGER.md) | [Profiler](PROFILER.md) | [CLI](CLI.md) | [Manager commands](MANAGER-COMMANDS.md)

**GXR Manager > Files** is a local file browser for the headset. It can download and upload
files, create folders, rename, move and delete. Normal reads and shared-storage writes need no
root. Enabling **Root** allows the same operations on system paths.

## Quick start

1. Connect the headset and open **GXR Manager > Files**.
2. Press **Load files**, then browse from `/sdcard` or type an absolute path.
3. Use **Download**, **Upload**, or drag files and folders into the current folder.
4. Select rows for **Rename**, **Move** and **Delete**. Enable **Root** only for paths outside
   shared storage.

Use the breadcrumb, **Home**, **Up**, the path field, or the mouse back and forward buttons to
navigate.

## Download and upload

- **Download** streams files. Browser mode uses the browser's download location.
- **Upload** writes to a temporary name, verifies it, then moves it into place. Existing names
  prompt before replacement. The limit is 8 GB per file.
- Dragging folders preserves relative structure. Empty folders are skipped.
- Symlinks download as their target file.

## New folder, rename and move

**New folder**, **Rename** and **Move** operate on the current selection. Moving a folder into
itself or a subfolder is rejected. Conflicts prompt before replacing.

## Delete and protected paths

- Select one or more items, then press **Delete**.
- Deleting a folder removes everything inside it. The dialog says so.
- **With root enabled, type `DELETE` to confirm.**
- These paths and their critical subtrees are refused even with root:
  `/`, `/system`, `/vendor`, `/product`, `/apex`, `/metadata`, `/persist`, `/data`,
  `/data/system`, `/data/app`, `/data/misc`, `/data/vendor`, `/data/adb`, `/data/user`,
  `/data/user_de`, `/data/local`, `/data/dalvik-cache`, `/data/tombstones`, `/data/media`,
  `/storage`, `/sdcard`, `/mnt`, `/proc`, `/sys`, `/dev`.
  `/data/local/tmp` remains writable when root is enabled.

## Root access

Root is **off by default** and **resets when the manager restarts**. Enabling it asks for
confirmation and verifies `su -c id`. Operations then use `su -c`. The protected list above still
applies to writes.

## Safety

- Every operation is checked against the protected list.
- Names and paths are validated and shell-quoted.
- Mutations are appended to `reports/files/file-actions.jsonl` with the action, paths and root
  state.
- File management is not available in offline HTML reports.

## Troubleshooting

| Symptom | What to try |
|---|---|
| `no adb device` | Reconnect wireless ADB. See [device selection](CLI.md#device-selection). |
| `permission denied` | Enable **Root** for that path, or choose a folder under `/sdcard`. |
| A folder download is refused | Folders are not downloaded recursively. Open the folder and select files. |
| Upload fails with a size error | The file is over 8 GB. Use the Installer for large APK or OBB sets. |
