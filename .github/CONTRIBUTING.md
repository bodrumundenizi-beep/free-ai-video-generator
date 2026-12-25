# Contributing

Thanks for wanting to help. This is a one-person project, so replies may take a few days.

## You don't write code?

You can still help a lot:

- **Report a problem.** In the app: **Settings → Help & about → Report a problem**. It fills in the technical details and takes out your keys and your user name. You can also [open an issue](https://github.com/bodrumundenizi-beep/free-ai-video-generator/issues/new/choose).
- **Suggest an idea** in an [issue](https://github.com/bodrumundenizi-beep/free-ai-video-generator/issues/new/choose).
- **Ask a question** in [Discussions](https://github.com/bodrumundenizi-beep/free-ai-video-generator/discussions).
- **Correct the [wiki](https://github.com/bodrumundenizi-beep/free-ai-video-generator/wiki)** or the README: tell me what is wrong or unclear.

Please report security problems [privately](https://github.com/bodrumundenizi-beep/free-ai-video-generator/security/policy), not in an issue.

## You want to change the code?

1. **Open an issue first**, unless it is a small fix. Then you don't spend time on something that doesn't fit the app.
2. Set it up as described in [Run from source](https://github.com/bodrumundenizi-beep/free-ai-video-generator#run-from-source). You need Windows, Python 3.10 or newer, and Rust.
3. Make one change per pull request.
4. Run the tests: `python -m pytest`. If you changed the engine, also run the `shell/test_*.py` file that fits, such as `python shell/test_engine.py`.
5. Open the pull request and say how you tested it. For something you can see, add a picture.

| Folder | What is in it |
|---|---|
| `shell/ui` | The window, written in Slint |
| `shell/src` | The program behind the window, in Rust |
| `shell/*.py` | The engine that the window talks to |
| `src/vidgen` | Scripts, voices, pictures and rendering |
| `tests` | The tests |

## What fits the app

- It stays free, with no account and no tracking.
- The writing, the voices and the AI pictures run on the user's own PC.
- Everything happens inside the one app window.
- Models, music, fonts and pictures need a licence that allows free sharing. New ones go into [THIRD-PARTY-LICENSES.md](https://github.com/bodrumundenizi-beep/free-ai-video-generator/blob/main/THIRD-PARTY-LICENSES.md).
- Tests don't use the internet.

Code made with the help of AI is welcome, if you have read it, understood it and tested it yourself.

By contributing you agree that your work is published under the project's [MIT licence](https://github.com/bodrumundenizi-beep/free-ai-video-generator/blob/main/LICENSE), and that you follow the [code of conduct](CODE_OF_CONDUCT.md).
