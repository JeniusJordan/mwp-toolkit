# mwp-toolkit

Small standalone tools for working with AI agents. Each tool uses only the Python 3 standard library.

| Tool | What it does |
| --- | --- |
| [run-local](#run-local) | Sends one prompt to a local Ollama model and prints the answer. |
| [scrub-check](tools/scrub-check/README.md) | Scans a folder for personal data and secrets before you publish it. |
| [read-and-log](tools/read-and-log/README.md) | Prints a file and records which agent read it. |

## run-local

`run-local.py` sends one prompt to a local Ollama model and prints the answer.

It also prints one summary line: the model, load time, generation time, total time, token count, and GPU readings from before and after the run.

It uses only the Python standard library. You need Python 3 and Ollama running on the same machine.

## Quick start

See the options:

```
python run-local.py --help
```

Real output from that command:

```
usage: run-local.py [-h] --model MODEL (--prompt PROMPT |
                    --prompt-file PROMPT_FILE) [--system SYSTEM |
                    --system-file SYSTEM_FILE] [--out OUT] [--log LOG]
                    [--think] [--timeout TIMEOUT] [--keep-alive KEEP_ALIVE]

Run one local Ollama /api/generate request (stream: false) with before/after
nvidia-smi readings. Standard library only.

options:
  -h, --help            show this help message and exit
  --model MODEL         Ollama model name, e.g. qwen3.5:9b
  --prompt PROMPT       Prompt text
  --prompt-file PROMPT_FILE
                        Path to a UTF-8 prompt file
  --system SYSTEM       Optional system prompt text
  --system-file SYSTEM_FILE
                        Path to a UTF-8 system prompt file
  --out OUT             Write the response text to this file (UTF-8, no BOM)
  --log LOG             Append a run record (timestamp, model, timings, GPU)
                        here
  --think               Send think: true (default: think: false)
  --timeout TIMEOUT     HTTP timeout in seconds (default: 300)
  --keep-alive KEEP_ALIVE
                        Optional keep_alive, e.g. 0 to unload right after the
                        run, or 5m

Without --out, stdout gets the response text followed by the one-line summary.
With --out, the response is written to that file (UTF-8, no BOM) and stdout
gets only the one-line summary. Errors go to stderr with a non-zero exit.
```

Example run. This command was not run for this README, so no model output is shown:

```
python run-local.py --model qwen3.5:9b --prompt "Say hello in one sentence."
```

Other options:

- `--prompt-file <file>` reads the prompt from a file instead of `--prompt`.
- `--system` or `--system-file` adds a system prompt.
- `--out <file>` writes the answer to a file. The screen then shows only the summary line.
- `--log <file>` appends a record of the run: time, model, timings, and GPU.
- `--think` asks the model to think before answering.
- `--timeout <seconds>` sets the wait limit. The default is 300.
- `--keep-alive 0` unloads the model right after the run.

Exit code 0 means success. Any other exit code means an error, and the error goes to stderr.

See [CHANGELOG.md](CHANGELOG.md) and [CREDITS.md](CREDITS.md). Licensed under the [MIT License](LICENSE).
