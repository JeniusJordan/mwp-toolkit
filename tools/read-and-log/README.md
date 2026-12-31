# read-and-log

Print a file and append one JSON line recording who read it. Requires Python 3, with no extra packages.

```sh
python tools/read-and-log/read-and-log.py --agent my-agent CONTEXT.md
python tools/read-and-log/read-and-log.py --agent my-agent --root ./my-workspace CONTEXT.md
```

The default workspace root is the current directory. Set `MWP_SRC_ROOT` or pass `--root` to use another folder. `--root` takes precedence.

By default, reads are appended to `.mwp/agent-reads.log` in the workspace root. Use `--log-file` to choose another log. `--task` and `--model` add task and model information. If logging fails, the script prints a warning and still returns the file contents.

Error messages show paths relative to the workspace root, or replace your home and temporary folders with `%USERPROFILE%` and `%TEMP%`. The printed file contents are unchanged.
