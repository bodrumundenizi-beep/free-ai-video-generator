# Third-party components

AI Video Studio's own source is MIT (see `LICENSE`). The released installer and
portable ZIP redistribute the components below, each under its own licence.

| Component | Licence | Notes |
|---|---|---|
| [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter) | MIT | The whole interface |
| [MoviePy](https://github.com/Zulko/moviepy) | MIT | Video assembly |
| [Requests](https://github.com/psf/requests) | Apache-2.0 | Pexels API calls |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | BSD-2-Clause | Locates and ships the ffmpeg binary |
| [edge-tts](https://github.com/rany2/edge-tts) | **LGPL-3.0** | The optional online voices |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | MIT | Runs the offline voice's model, the background remover and the eraser |
| [BiRefNet lite](https://github.com/ZhengPeng7/BiRefNet) (bundled model) | MIT | Remove background, see below |
| [LaMa](https://github.com/advimman/lama) (bundled model) | Apache-2.0 | Erase, see below |
| [espeak-ng](https://github.com/espeak-ng/espeak-ng) (bundled program) | **GPL-3.0** | See below |
| [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) (bundled program and realesr-animevideov3 model) | BSD-3-Clause, program MIT | Sharpens AI pictures; licences in `_internal/realesrgan` |
| [TAEF1](https://huggingface.co/madebyollin/taef1) (bundled model, by Ollin Boer Bohan) | MIT | Tiny decoder that finishes AI pictures faster; licence in `_internal/taef1` |
| [pywinstyles](https://github.com/Akascape/py-win-styles) | MIT | Mica backdrop |
| [three.js](https://github.com/mrdoob/three.js) r160 (bundled) | MIT | Draws the 3D what-if videos, see below |
| [Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox) people and motions (bundled) | MIT | The people in the 3D what-if videos; licence in `_internal/vidgen/explainer/people` |
| [LettuceDetect](https://github.com/KRLabsOrg/LettuceDetect) (downloaded model) | MIT | The what-if fact checker, see below |
| [Poly Haven](https://polyhaven.com) textures (downloaded when a video needs them) | CC0 | Real wall and floor textures in the 3D what-if videos; hosted on this project's `textures-v1` release |
| [Poly Haven](https://polyhaven.com) 360° photos and 3D models (downloaded when a video needs them) | CC0 | The photo places of the 3D what-if videos; hosted on this project's `places-v1` release |
| Cars of the "busy street" place, from [Objaverse](https://objaverse.allenai.org)/Sketchfab (downloaded when a video needs them) | CC-BY 4.0 | Each author is named in the place's `place.json` and in the `.credits.txt` saved beside every video that shows them |
| The classroom photo of the "lecture room" place: Lauri Veerde / Tallinn University of Technology, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Tallinn_University_of_Technology_360_-_rakenduslik_majandusteadus.jpg) (downloaded when a video needs it; cropped) | CC BY-SA 4.0 | Named in the place's `place.json` and in the `.credits.txt` saved beside every video that shows it |
| [Tokenizers](https://github.com/huggingface/tokenizers) | Apache-2.0 | Reads the fact checker's word list |
| [FFmpeg](https://ffmpeg.org/) (bundled binary) | **GPL-3.0** | See below |
| [Pillow](https://python-pillow.org/), [NumPy](https://numpy.org/) | MIT-CMU / BSD-3-Clause | Pulled in by MoviePy |

## The app's window: Slint (Slint Royalty-free License 2.0) and serde_json (MIT or Apache 2.0)

Since 5.8 the window is written in Rust with [Slint](https://slint.dev) by SixtyFPS GmbH, used under
the Slint Royalty-free Desktop, Mobile, and Web Applications License 2.0. As it asks, Settings >
Help shows "Made with Slint". The Rust libraries built into the app, with their versions, are
listed in `shell/Cargo.lock`; they are under permissive licences (MIT, Apache 2.0, BSD, Zlib,
Unicode and similar).

## edge-tts (LGPL-3.0)

edge-tts is imported into this application's process rather than modified.
The LGPL permits that from a differently-licensed program, including an MIT one,
provided the component itself stays LGPL, its licence text ships with the
distribution, and a user can replace it with their own version. The bundled copy
is unmodified upstream, and the source is at the link above.

## FFmpeg (GPL-3.0)

The bundled binary is `ffmpeg-win-x86_64-v7.1.exe`, the "essentials" Windows
build redistributed by imageio-ffmpeg and produced by
[gyan.dev](https://www.gyan.dev/ffmpeg/builds/). It reports
`--enable-gpl --enable-version3`, so **that binary is GPL-3.0**, not LGPL.

This application invokes ffmpeg as a **separate process**, never linking against
it, which is the "mere aggregation" case: shipping a GPL program alongside an
MIT one does not make the MIT code GPL. The obligation that does apply is to the
ffmpeg binary itself — its licence must accompany the distribution and its
source must be available. FFmpeg's source for this version is at
<https://ffmpeg.org/download.html> and the build configuration is published at
the gyan.dev link above.

If you would rather not redistribute a GPL binary at all, the alternatives are
to ship an LGPL ffmpeg build instead, or to not bundle ffmpeg and have the app
download it on first run.

## llama.cpp (MIT) and the Smart writer's model (Apache 2.0)

The Smart writer runs a language model on the user's PC. Two things are involved:

- **[llama.cpp](https://github.com/ggml-org/llama.cpp)** (MIT), the program that
  runs the model. Its unmodified Windows Vulkan build is bundled in the `llama`
  folder and started as a **separate process**. The build includes the LLVM
  OpenMP runtime (`libomp.dll`, Apache 2.0 with LLVM exceptions); its licence
  file ships beside it. The exact release and its checksum are pinned in
  `packaging/fetch_llama.py`.
- **[Qwen3 4B](https://huggingface.co/Qwen/Qwen3-4B-GGUF)** (Apache 2.0, Alibaba
  Cloud), the model. It is **not** part of this download: the installer or the
  app fetches the unmodified file `Qwen3-4B-Q4_K_M.gguf` from the publisher's
  Hugging Face page, and checks its SHA-256, pinned in `src/vidgen/writer.py`.
- **[Qwen3-VL 4B Instruct](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF)** (Apache 2.0,
  Alibaba Cloud), the Smart writer from 5.3 on: it writes and looks at pictures. Fetched the
  same way (`Qwen3VL-4B-Instruct-Q4_K_M.gguf` and `mmproj-Qwen3VL-4B-Instruct-Q8_0.gguf`).
  Qwen3 4B stays for AI pictures, which use it as their text part.

## The offline voice: Kokoro (Apache 2.0) and espeak-ng (GPL-3.0)

The voiceover is spoken on the user's PC. Three things are involved:

- **[Kokoro 82M](https://huggingface.co/hexgrad/Kokoro-82M)** (Apache 2.0), the
  speech model, and its speaker file. They are **not** part of this download: the
  installer or the app fetches the unmodified ONNX export published by
  [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) (MIT) and checks each
  file's SHA-256, pinned in `src/vidgen/localvoice.py`.
- **[ONNX Runtime](https://github.com/microsoft/onnxruntime)** (MIT) runs the model.
- **[espeak-ng](https://github.com/espeak-ng/espeak-ng)** (GPL-3.0) turns words
  into sounds. Its unmodified Windows build, with the English data only, is
  bundled in the `espeak` folder and run as a **separate program**: the app passes
  it text and reads back its output, and never links to it or loads it. Bundling
  an independent GPL program beside an MIT one is aggregation, which the GPL
  permits; espeak-ng itself stays GPL-3.0. Its licence text ships beside it
  (`LICENSE-espeak-ng-GPL-3.0.txt`), its source is at the link above, and the
  exact release and checksum are pinned in `packaging/fetch_espeak.py`.

## Remove background: BiRefNet lite (MIT)

The Image editor's **Remove background** runs
**[BiRefNet](https://github.com/ZhengPeng7/BiRefNet)** (MIT, Copyright (c) 2024 ZhengPeng),
the "lite" model, on the user's PC with ONNX Runtime. It is downloaded the first time Remove background is used,
from this project's GitHub release, and checked by SHA-256. It is the ONNX export published by [onnx-community/BiRefNet_lite-ONNX](https://huggingface.co/onnx-community/BiRefNet_lite-ONNX),
changed in one way: its weights are stored as 8-bit numbers and turned back into fp32 when it
loads. Its licence ships in the app's `birefnet` folder (`LICENSE-BiRefNet-MIT.txt`).
The original file, the change and both checksums are pinned in `packaging/fetch_birefnet.py`.

## Erase: LaMa (Apache 2.0)

The Image editor's **Erase** runs **[LaMa](https://github.com/advimman/lama)** (Apache 2.0,
Copyright (c) 2021 Samsung AI Center) on the user's PC with ONNX Runtime. It is downloaded the
first time Erase is used, from this project's GitHub release, and checked by SHA-256. It is the
ONNX export published by [Carve/LaMa-ONNX](https://huggingface.co/Carve/LaMa-ONNX)
(Apache 2.0), changed in one way: its weights are stored as fp16 and turned back into fp32 when it
loads. Its licence and a notice of that change ship in the app's `lama` folder
(`LICENSE-LaMa-Apache-2.0.txt`). The original file, the change and both checksums are pinned in
`packaging/fetch_lama.py`.

## AI images (optional): Z-Image Turbo (Apache 2.0) and stable-diffusion.cpp (MIT)

Nothing for AI images is part of this download. If the user presses Download in the
**AI images** tab, the app fetches three files and checks each one's SHA-256, pinned in
`src/vidgen/imagegen.py`:

- **[Z-Image Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo)** (Apache 2.0, Alibaba),
  the picture model, as the unmodified GGUF file published by
  [leejet](https://huggingface.co/leejet/Z-Image-Turbo-GGUF).
- Its picture decoder (`ae.safetensors`, Apache 2.0), from
  [Comfy-Org/z_image_turbo](https://huggingface.co/Comfy-Org/z_image_turbo).
- **[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp)** (MIT), the
  program that runs them: its unmodified Windows Vulkan build from its GitHub releases,
  unpacked into the user's profile and started as a **separate process**.

The model reads the description with the Smart writer's Qwen3 4B file (above).

*This is a description of the licences involved, not legal advice.*

## Background music (CC0, public domain)

The tracks in `assets/music` are dedicated to the public domain under
[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/): they may be used in videos,
including monetised ones, with no credit required. They were converted to 128 kbps MP3; the
file names start with the mood the app uses to pick them.

| File | Original | Author | Source |
|---|---|---|---|
| `calm - Chill Lofi.mp3` | Chill lofi inspired | omfgdude | https://opengameart.org/content/chill-lofi-inspired |
| `calm - Lofi Loop.mp3` | Lofi Hip Hop Loop | omfgdude | https://opengameart.org/content/lofi-hip-hop-loop |
| `calm - Bossa.mp3` | Bossa Nova (8bit Bossa) | Joth | https://opengameart.org/content/bossa-nova |
| `upbeat - Rhythm Factory.mp3` | Rhythm Factory | Zane Little Music | https://opengameart.org/content/rhythm-factory |
| `upbeat - Summer Sunday.mp3` | Summer Sunday | celestialghost8 | https://opengameart.org/content/summer-sunday |
| `dramatic - The Field of Dreams.mp3` | The Field Of Dreams | pauliuw | https://opengameart.org/content/the-field-of-dreams |
| `dramatic - Next to You.mp3` | Next to You | Joth | https://opengameart.org/content/next-to-you |
| `dramatic - Snowfall.mp3` | Snowfall (looped version) | Kistol | https://opengameart.org/content/snowfall |

## Moving pictures (optional, beta): Wan 2.2 TI2V 5B and umt5-xxl (Apache 2.0)

"Moving pictures" in the AI images tab downloads three files, each pinned to a commit and
checked by SHA-256, and runs them with the same stable-diffusion.cpp program (MIT):

| File | What | Licence | Source |
|---|---|---|---|
| `wan2.2-ti2v-5b-Q4_K_M.gguf` | Wan 2.2 TI2V 5B by Wan-AI (Alibaba), GGUF by QuantStack | Apache 2.0 | https://huggingface.co/QuantStack/Wan2.2-TI2V-5B-GGUF |
| `wan2.2-vae.safetensors` | Wan 2.2 video decoder | Apache 2.0 | same |
| `taew2_2.safetensors` | Wan 2.2 tiny decoder (TAEHV) by Ollin Boer Bohan | MIT | https://github.com/madebyollin/taehv |
| `umt5-xxl-encoder-Q4_K_M.gguf` | umt5-xxl text encoder by Google, GGUF by city96 | Apache 2.0 | https://huggingface.co/city96/umt5-xxl-encoder-gguf |

Nothing of these is bundled in the installer.

## My voice (optional, beta): KittenTTS 2 (Stellon Labs Community License) and PyTorch (BSD-3)

"Make my voice" installs the voice pack on PCs with an NVIDIA graphics card (6 GB or more).
Nothing of it is bundled in the installer; everything is pinned and checked by SHA-256
(`src/vidgen/voicepack.py`, `src/vidgen/voicepack_lock.py`):

| What | Licence | Source |
|---|---|---|
| KittenTTS 2 voice model by KittenML (Stellon Labs), revision `1f00fee5` | Stellon Labs Community License: free for research, non-commercial use, and commercial use under USD $1M yearly revenue or total funding; attribution required | https://huggingface.co/KittenML/kitten-tts-2 |
| Its speaker encoder (`speaker/`) | MIT | same |
| `kittenml` 0.9.6, the program that runs it | Apache 2.0 | https://pypi.org/project/kittenml/ |
| chatterbox-turbo s3gen decoder by Resemble AI, revision `749d1c1a` | MIT | https://huggingface.co/ResembleAI/chatterbox-turbo |
| PyTorch 2.11 (CUDA 12.8) and torchaudio | BSD-3-Clause; the NVIDIA CUDA libraries it ships under NVIDIA's own licence | https://pytorch.org |
| Python 3.12.10 (embeddable) | PSF License | https://www.python.org |
| pip 25.2 and the 80-odd libraries listed in `voicepack_lock.py` (numpy, transformers, diffusers, librosa and others) | each under its own open-source licence (MIT, BSD, Apache 2.0, ISC, PSF) | PyPI |

Voices made with it are made from the user's own recording, on their PC; the recording and the
voice stay there.

## Promo videos: ideas from /brag (MIT), fonts (SIL Open Font License 1.1)

The promo video's rules (hook first, reading time, seven tones, one-by-one reveals) follow the
`/brag` skill by Shunit Haviv Hakimi (https://github.com/latent-spaces/brag), MIT License,
Copyright (c) 2026 Shunit Haviv Hakimi. No code or music from it is included; its music is
under a different licence (CC BY 4.0) and is not used.

| Font | Author | Licence |
|---|---|---|
| Bricolage Grotesque | Mathieu Triay | SIL Open Font License 1.1 |
| Atkinson Hyperlegible | Braille Institute of America | SIL Open Font License 1.1 |

The frames are drawn by a Chromium browser already on the user's PC (Microsoft Edge, Google
Chrome or Brave); none is included.

## Promo video sound effects (CC0, public domain)

Ten short sounds in `assets/sfx`, chosen with /brag's sound analysis: four from the Kenney
sound packs by Kenney (https://kenney.nl, CC0 1.0) and six key presses from "Keyboard Soundpack
#1" by unicae_games (https://opengameart.org, CC0). See `assets/sfx/README.md`.

## Promo videos without a browser: pywebview (BSD-3-Clause) and pythonnet (MIT)

On a PC with no Edge, Chrome or Brave, promo videos are drawn by Windows' own WebView2 runtime
(part of Windows; not included) inside a small helper window. That window is opened with
[pywebview](https://github.com/r0x0r/pywebview) (BSD-3-Clause, Copyright (c) 2014-2017 Roman
Sirokov), which reaches WebView2 through [pythonnet](https://github.com/pythonnet/pythonnet)
(MIT) and clr_loader (MIT), with proxy_tools (MIT) and bottle (MIT). Microsoft's
WebView2 SDK libraries that pywebview ships (`Microsoft.Web.WebView2.Core.dll`,
`Microsoft.Web.WebView2.WinForms.dll`) are under Microsoft's WebView2 SDK licence (BSD-style).

## 3D what-if videos: three.js (MIT), LettuceDetect (MIT) and facts from Wikipedia (CC BY-SA 4.0)

The 3D places, people and moving parts are drawn by **[three.js](https://threejs.org)** r160
(MIT, Copyright 2010-2023 Three.js Authors), which ships inside the app in
`_internal/vidgen/explainer/lib`. The places themselves (`kit/`) are this project's own code.

The people and how they move come from the **[Microsoft Rocketbox](https://github.com/microsoft/Microsoft-Rocketbox)**
avatar library (MIT, Copyright (c) 2020 Microsoft), converted and shortened for this app.

The facts each what-if is written from are sentences from **[Wikipedia](https://www.wikipedia.org)**
articles (CC BY-SA 4.0). The app looks them up when a what-if is written and names the articles
under the story ("From Wikipedia: ...").

Steps that may go beyond those facts are marked by **[LettuceDetect](https://github.com/KRLabsOrg/LettuceDetect)**
(MIT, Copyright (c) 2025 KR Labs): the model
[KRLabsOrg/lettucedect-base-modernbert-en-v1](https://huggingface.co/KRLabsOrg/lettucedect-base-modernbert-en-v1),
revision `bbd77832`, fine-tuned from [ModernBERT](https://huggingface.co/answerdotai/ModernBERT-base)
(Apache 2.0, Answer.AI), exported to ONNX at half precision. It is downloaded during setup or on the
first what-if, from this project's GitHub release, and checked by SHA-256. Its question template is
copied word for word from the `lettucedetect` package (MIT). Its word list is read with Hugging
Face's [Tokenizers](https://github.com/huggingface/tokenizers) (Apache-2.0).
