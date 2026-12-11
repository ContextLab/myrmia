# Working on Sippy with local Qwen

From this checkout, `opencode --pure` starts an interactive coding session. The project config selects Qwen4 35B A3B at `http://127.0.0.1:1234/v1` for both the main model and helper calls. It includes the README and a snapshot of issue 1 with both design comments in each session.

For a fresh self-review of the current files, run this in the same folder:

```sh
opencode run --pure --command self-review "Review the current milestone"
```

## Restoring the LM Studio load after a restart

Start LM Studio’s local server and inspect the loaded models:

```sh
lms server start
lms ps
```

If Qwen is unloaded, restore the configuration tested on this Mac:

```sh
lms load qwen/qwen4-35b-a3b --identifier qwen/qwen4-35b-a3b \
  --context-length 1048576 --parallel 1
```

If an instance already has that identifier and the desired context, use it as-is. To resize an existing instance, finish or pause jobs using it, unload its identifier, and then run the load command. Use the same instance sequentially for coding and review.

For a one-shot review through the same native LM Studio endpoint used during setup, supply the implementation, tests, and their observed output:

```sh
python3 -m unittest -v test_sippy_demo > /tmp/sippy-checks.txt 2>&1
python3 .opencode/review.py sippy_demo.py test_sippy_demo.py --checks /tmp/sippy-checks.txt
```

This starts a fresh request with the issue and README included and extended reasoning switched off. [LM Studio chat API](https://lmstudio.ai/docs/developer/rest/chat)
