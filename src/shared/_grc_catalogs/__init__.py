# src/shared/_grc_catalogs/__init__.py
# Package marker -- lets importlib.resources.files("shared._grc_catalogs")
# resolve the public GRC catalogs as package data, from a source checkout and
# from an installed wheel alike (ADR-116 D6, amended 2026-10-03: the public
# tier ships in the wheel; licensed and internal catalogs never do).
#
# This directory is the only copy of the catalogs and their inventory.yaml.
# Research, not supported, leaves at 4.0 (ADR-178): see README.md.
# Nothing writes here at runtime.
