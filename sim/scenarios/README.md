# Scenarios

Five foundational scenarios, one per phenomenon: `trust`, `linkability`, `crossing`, `convoy`
and `refill`. Each has variants (`[variants.<name>]`, started as `../vnapctl up crossing:min3`).
`controls/` holds pass/fail controls; `templates/` links the scenarios the service offers its
users. `crossing-8` is the crossing at twice the density (8 vehicles, two per arm), for the
8-vehicle condition of the joint experiment, and `crossing-12` at three times (12 vehicles,
three per arm), the second stage A's condition; neither is a template. `../vnapctl scenarios` lists them all.

- **The format:** [docs/reference/scenario-format.md](../../docs/reference/scenario-format.md)
  (also `../vnapctl schema`).
- **Which scenario does what:** [docs/operations/vnapctl.md](../../docs/operations/vnapctl.md#walkthrough).
