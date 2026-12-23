# GRC catalogs

> **Research, not supported — leaves at 4.0 ([ADR-178](https://github.com/DariuszNewecki/CORE/blob/main/.specs/DECISIONS.md)).**
> These catalogs are read by the engines that do not audit code and their commands
> (`core-admin grc gap-analysis`, `core-admin record check`). They stay frozen as
> shipped until those engines leave CORE at 4.0.
> No support, no new work.

This is the only copy: the repository and the installed package both read it.
`inventory.yaml` lists each framework catalog, its sources and its status;
`public/` holds the catalogs that ship with CORE.
