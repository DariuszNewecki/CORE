# Example CORE plug-in

Packaged as a CORE plug-in (ADR-177). See `docs/write-a-plugin.md`.

- A file engine (`example_no_todo_gate`) and the catalog that uses it (`example_no_todo`).
- A record engine (`example_order_gate`) with its own record format (`warehouse-order/1`) and record catalog
  (`example_order_rules`).

```
pip install -e examples/plugin-example
core-admin plugin list
core-admin plugin check core-plugin-example
```

Judge the example records (needs a CORE later than 3.4.5):

```
core-admin record check examples/plugin-example/records/order_pass.json --catalog example_order_rules
core-admin record check examples/plugin-example/records/order_fail.json --catalog example_order_rules
core-admin record check examples/plugin-example/records/order_refused.json --catalog example_order_rules
```

They give a pass (exit 0), a fail (exit 1) and a refusal (exit 3: the catalog does not judge that format).
