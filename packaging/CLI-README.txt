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

Extract these files anywhere. The profiler CLI writes runs and reports next to
its executable; use GXR_RUNTIME_DIR to choose a different runtime folder.

Examples
--------

  gxr-profiler-cli.exe --help
  gxr-profiler-cli.exe devices
  gxr-profiler-cli.exe record --name before --duration 300
  gxr-manager-cli.exe status
  gxr-home-creator-cli.exe version

See docs/CLI.md in the repository for the full command reference.
