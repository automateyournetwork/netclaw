# Contract: `lint-query`

```
scripts/cisco-iq-enable.sh lint-query --file <query.json> [--json]
```

Offline. Exit 0 when the body follows the documented rules, 1 with a list of problems, 2 when the file cannot be read. It flags:

- `startsWith`, `endsWith`, `matches`
- string methods on tag values
- `in [null]`
- a missing or out-of-range `max` (0–100)
- a missing `orderby` on an ordinary read
- `count` with `after` on an ordinary read
- `max: 0` without `count`
- on grouped reads: `select` or `max: 0`
- on an expand: `count` with `after`, or `max` outside 1–100

Passing the linter does not prove Cisco IQ accepts the body: `describe` and the live server decide.
