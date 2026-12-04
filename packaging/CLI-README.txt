GXR Tools CLI executables
=========================

This archive contains the optional terminal builds:

  gxr-profiler-cli.exe
  gxr-manager-cli.exe
  gxr-home-creator-cli.exe

For normal desktop use, download the three GUI executables instead:

  gxr-profiler.exe
  gxr-manager.exe
  gxr-home-creator.exe

Extraction
----------

Extract these files into the same folder as the GUI executables if you want the
profiler CLI recording lock to be shared with GXR Manager. If you extract them
elsewhere, set GXR_STATE_DIR to the folder containing recording.json.

The profiler CLI also writes runs and reports next to its executable. Use
GXR_RUNTIME_DIR to choose a different runtime folder.

Examples
--------

  gxr-profiler-cli.exe --help
  gxr-profiler-cli.exe devices
  gxr-profiler-cli.exe record --name before --duration 300
  gxr-manager-cli.exe status
  gxr-home-creator-cli.exe version

See docs/CLI.md in the repository for the full command reference.
