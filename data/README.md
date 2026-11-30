# data

The twin's databases. They are not in git.

- `twin/twin.sqlite`: the published history. Nothing may write to it.
- `twin/twin-plant-state.sqlite`: the plant's own future (work queue, counters, clock), beside the history.
- `runs/`: one folder per run, created through the API. At most 20.
