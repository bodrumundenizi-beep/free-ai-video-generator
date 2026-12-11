# AI Video Studio

**[🌐 Website](https://freeaivideostudio.com/) · [⬇ Download for Windows](https://github.com/bodrumundenizi-beep/free-ai-video-generator/releases/latest)**

A professional-grade automated video generation tool that turns written scripts
into fully edited, high-quality videos. Pick the visuals in words, write the
narration, and it fetches matching stock footage from Pexels, generates a neural
voiceover, and renders a 1080p or 720p MP4 in portrait or landscape.

<p align="center">
  <img src="docs/promo.gif" width="560" alt="A promo video of AI Video Studio, made by its own Promo video feature"><br>
  <em>A promo of AI Video Studio, made by the app's own Promo video feature (new in 5.3).</em>
</p>

## Features
- **3D what-if videos:** Type a what-if ("What if an asteroid hit the Earth?"); the app reads the facts on Wikipedia, works out what would happen from those facts only, and acts it out in 3D in one of 14 places. Steps the facts don't cover say so honestly. Short (9:16) or long (about 5 minutes, 16:9). See [3D what-if videos](#3d-what-if-videos).
- **Picture stories:** Type an idea ("a car follows a woman home at midnight") and get a narrated story video: every scene drawn in one look with the same main character, one big word on screen at a time. Say what must happen and how it ends, if you like.
- **Paste text, get a video:** On Home, press **Make new video**, paste an article, a tip or your notes and press **Make video**.
- **Storyboard:** See the video as a card per scene before it is made. Change a line, swap a clip, make another AI picture, reorder scenes, and hear any line read out.
- **Dashboard:** How many videos you made and how long they run, a chart of the last 8 weeks, the voice and shape you use most, recent videos, storage, and what's set up.
- **My videos:** Every video you make is kept on the My videos page. Open it again in the Storyboard, change it, make a copy in the other shape or voice, rename it, search. An unfinished Storyboard is kept as a draft.
- **Tell it what to change:** Type "make it shorter" or "more exciting start" and the built-in AI rewrites the script; you see what changed before anything is rendered.
- **Paste any text, get a script:** Paste plain text, say who the video is for and how long it should be, and a built-in open-source AI writes the script. It runs on your PC: no account, no key, nothing sent anywhere.
- **Automated Stock Footage:** Automatically fetches relevant video clips from Pexels or Pixabay, and picks the one whose description fits the scene best. With the Smart writer, each clip is looked at before the video is made and swapped if it shows something else.
- **Drawn styles:** Blackboard chalk or flat-colour drawing, each scene drawn on screen. Fast on any PC.
- **Facts from Wikipedia:** Ask for "top 5..." and the Smart writer reads Wikipedia instead of guessing.
- **Templates and batches:** Start from Tech tip, Story, Top 5 or Motivation, or make several videos in one go.
- **Moving AI pictures (beta):** With a graphics card, an AI picture can become a short moving clip.
- **Music included:** Eight public-domain tracks, picked by the video's mood.
- **Two versions in one go:** Optionally render the same script twice with different clips, and keep the better one.
- **Pick a length:** Fit the video to 15, 30 or 60 seconds, or make a long video of 3, 5 or 10 minutes in chapters, with a live estimate as you type.
- **Neural AI Voices, on your PC:** 20 natural-sounding male and female voices from an open-source speech model that runs offline. No account, no key, no service that can be switched off.
- **AI pictures (optional):** With a good graphics card, an open-source image model on your PC draws a picture for the scenes stock footage has nothing for. It also works on an Intel iGPU.
- **Animated cards:** Key combos like `Win + V`, big numbers and short lists are drawn over the footage, because no stock clip can show them.
- **Smart Script Parser:** Automatically reads your script line-by-line using `Visual:` and `Voice:` tags.
- **Windows 11 Fluent interface:** Settings-app style segmented controls, smooth page transitions, dark and light themes with Mica, and live render progress.
- **Auto-captions:** The spoken words are burned into the video, a few at a time, with the word being said highlighted. An `.srt` subtitle file is saved too.
- **Watch it straight away:** When a render finishes, the video plays inside the app, with sound.
- **Ready to post:** Every video gets a thumbnail and a suggested title, description and tags, with Copy buttons. Nothing is posted for you.
- **Thumbnail editor:** Change the thumbnail with text, arrows, circles, stickers and Pexels or Pixabay photos.
- **Your photos in the video:** Add up to 10 photos to Make new video. The app sees what is in each one, writes the script around them and puts each photo in the scene about it.
- **Image editor:** Paint a part of a photo and **Change** it with words ("make the car green"), **Erase** it, or **Remove the background**, all on your PC.
- **Promo videos:** A 15 to 25 second launch video for your own app or website, from its folder, README or GitHub link. See [Promo videos](#promo-videos).
- **Tutorials:** Show how you do something in any app; it becomes a tutorial with zooms, a smooth cursor, labels, steps, a voice and music. Or let the app do the clicks. See [Tutorials](#tutorials).
- **Other languages:** Make the same video in Spanish, French, Italian, Portuguese or Hindi.
- **Sound effects:** A soft pop when a card appears, made by the app itself.
- **Portrait or landscape:** 9:16 for Shorts and TikTok, 16:9 for YouTube, at 1080p or 720p.
- **End-to-End Automation:** Fetches, generates, matches duration, and stitches everything into a final `.mp4`.

## Download

Get the latest [release](../../releases/latest):

| | |
|---|---|
| **`AIVideoStudio-x.y.z-setup.exe`** | Normal install. Adds a Start menu entry and an uninstaller. Installs for your user only, so it never asks for administrator rights. |
| **`AIVideoStudio-x.y.z-portable.zip`** | No install. Unzip anywhere and run `AIVideoStudio.exe`. |

**No Python, no pip, no separate FFmpeg install** — everything is in the download.

**Updating:** the app tells you when a newer version is out. Press **Update now**:
the app downloads the new version, checks it, puts it over the old one and reopens.
This works for the installed version and, from 4.2.1, the portable one (unless its
folder is somewhere Windows won't let it write, such as Program Files). Your settings,
API keys, projects and the Smart writer are kept.
(Running from source still needs all three; see below.)

**The AI models are a separate 3.4 GB download:** the voice (0.4 GB) and the Smart writer (3 GB). The installer fetches both during setup (and, if you leave its box ticked, the 0.2 GB AI photo tools for the Image editor); the portable version fetches the voice the first time you make a video and the Smart writer the first time you use **New from text**. They are downloaded once and kept when you update the app. See [New from text](#new-from-text) below.

### System requirements

| | Needs |
|---|---|
| **Windows** | 10 or 11, 64-bit |
| **Memory (RAM)** | 16 GB. The Smart writer uses about 5 GB while it writes; if the PC is short of memory, the app uses Quick split. |
| **Disk** | About 3.5 GB: the app (0.3 GB) and its AI models (2.9 GB). AI pictures add 4.2 GB. |
| **Graphics card** | Not needed. It only speeds up the optional extras: AI pictures, Moving pictures and My voice. |

### Windows will warn you the first time

These builds are not code-signed, because a signing certificate costs several
hundred dollars a year. Free open-source signing (the
[SignPath Foundation](https://signpath.org/)) asks for a more widely known project
first, so the plan is to apply again later. Until then, SmartScreen will show **"Windows protected your PC"**,
where the only obvious button is *Don't run*. Click **More info** → **Run anyway**.

You can confirm you have the real file by checking its hash against
`SHA256SUMS.txt` on the release page:

```powershell
Get-FileHash .\AIVideoStudio-5.7.0-setup.exe -Algorithm SHA256
```

## The quick way

1. On **Home**, press **Make new video**, paste your text into the **From text** box and press **Make video**.
2. Check the three answers the app suggests (who it is for, how long, where it will be
   posted) and press **Write script**, then **Use this script**.
3. The **Storyboard** opens: one card per scene, with its picture and its line. Change what
   you don't like, then press **Make video**.

Tick **Make it straight away** next to Make video to skip step 3.

**Templates:** above the box, pick **Tech tip**, **Story**, **Top 5** or **Motivation**
and the questions in step 2 come already answered (who it is for, how long, captions,
cards, the music's mood). **Top 5** also writes the video as a countdown.

**Several at once** (on the Make new video page): paste one text or topic per block, with an empty line between them, and
press **Start**. Each becomes its own script and video, one after another, and its own card
on the My videos page. Up to 20 at a time.

![Home](docs/home.png)

![Dashboard](docs/dashboard.png)

## Storyboard

The Storyboard is the same video as the script, shown as cards. Everything you change
there is written into the script, and the other way round.

![Storyboard](docs/storyboard.png)

| On each card | What you can do |
|---|---|
| The picture | **Another clip** steps through up to six stock clips. **Make picture** / **Make another** draws the AI picture now, and the video then uses exactly that one. **Use an AI picture** and **Use a stock clip** switch the scene between the two. |
| The line | Edit it in place. **Hear it** reads that one line in the chosen voice. |
| The search words or picture description | Edit in place; the picture reloads. |
| The card | Add, change or remove a `Win + V` style card. |
| Up, Down, Add, Delete | Change the order, add a scene, remove one. |

**Undo** and **Redo** (or Ctrl+Z and Ctrl+Y) step back and forward through up to 50
changes made in the Storyboard, including a "Change it" rewrite.

**Timeline:** under the cards, one block per scene, as wide as the scene is long. Drag a
block's right edge to set how long that scene lasts (half-second steps, 1 to 30 s; it turns
yellow if the line no longer fits), double-click it to go back to automatic, click it to
jump to its card.

### Tell it what to change

At the bottom of the Storyboard, and in the window that opens when a video is finished,
there is a box: **Say what to change**. Type it in your own words and press **Change it**:

- "make it shorter", "make the start more exciting", "sound more serious", "write it for kids"
- "remove the part about pinning", "put the last scene first"
- "the third picture should be a cat on a laptop", "add a line telling people to subscribe"

The Smart writer rewrites the script, the Storyboard marks the scenes that **changed**, and
nothing is rendered until you press **Make video**. Scenes that did not change keep their
clips and pictures.

It changes the script only: not the voice, the captions or the music, which you set on the
Storyboard. It needs the Smart writer download, and it is a small AI model: if it changes
nothing, or the wrong thing, say it another way or edit the card yourself. Ctrl+Z on the
Script editor brings the old lines back.

## My videos

Every video you make is saved as a project: its script, its settings (shape, voice,
captions, look, length, music) and its AI pictures. The **My videos** page shows them as
cards, newest first, with a search box for titles and scripts.

![My videos](docs/projects.png)

| On each card | What it does |
|---|---|
| **Open** | Puts the video back in the Storyboard with its settings and AI pictures, ready to change and make again. |
| **Change it** | Opens it and takes you to the **Say what to change** box. |
| **Play**, **Show in folder** | The video file. |
| **Make a copy** | The same video in the other shape (9:16 or 16:9) or with another voice. Same shape: the AI pictures are reused. Another shape: new pictures are made. |
| **Rename** | Type a new name and press Enter. |
| **Delete** | Removes the project and its saved pictures. Your video file is kept. |

A Storyboard you leave without making the video is kept too, as a **Draft** card.
Videos made with versions before 4.2 are not listed: their scripts were not saved.

## First run

The very first time, a short four-screen tour shows how the app is used. It is not shown
again after an update; **Settings → Help & about → Show the tour** brings it back.

The app needs **one free stock footage key**, from either
[Pixabay](https://pixabay.com/api/docs/) or [Pexels](https://www.pexels.com/api/).
Neither is required: one of the two is enough. The first time you open the app,
a **Welcome** window walks you through it: choose Pixabay or Pexels, open its
page, copy your key, paste it in, and press **Test key** to check it works. You
can reopen the window later from **Settings → Help & about → Setup guide**, or paste a key into
**Settings**.

With both keys set, the app searches Pexels and Pixabay together and gives each scene the
clip that fits it best, from either site (Settings → Footage keys → **With both keys** can
ask one site first instead). Scripts that only use your own files (see `local:`
below) need no key at all.

**No key at all?** If you have downloaded [AI pictures](#ai-pictures-optional) (they need a
good graphics card), the app draws a picture for every scene and never asks for a key. When
the video is done it mentions once that a free key would add real video clips; tick **Don't
show again** and it won't.

Keys are kept in **Windows Credential Manager** (under `AIVideoStudio/...`), not in the settings
file. Updating from 5.2 or older moves them there by itself; uninstalling the app removes them.

![Settings](docs/settings.png)

## New from text

You don't have to write the script format by hand. Paste your text in **Make new video**, or press
**New from text** on the Script editor (Settings → Advanced):

**An idea works too.** Type a short request instead of a text, such as "write a scary story
about being followed at night" or "make a video about black holes", and the Smart writer
writes it from scratch: for a story, something happens in every scene (a start, rising
tension, a turn, an ending). A pasted text is rewritten as before.

1. **Paste your text** and press **Analyse**. Any plain text works: notes, an
   article, a list.
2. **Check the answers.** The app reads the text and picks who the video is for
   (what it is about, the age group), how long it should be and its shape. You
   also choose where it will be posted. Change anything that isn't right.
3. **Write script.** Read the result, press **Write again** if you want a
   different version, then **Use this script** to put it in the editor.

![New from text](docs/newfromtext.png)

### Your photos

Press **+ Add photos** under the text to add up to 10 photos (`.png .jpg .jpeg .webp
.bmp`). When you press **Analyse**, the Smart writer looks at each one and writes a
sentence about what is in it ("A red tractor is driving through a field of green
wheat"). Fix the sentence if it's wrong, or type your own.

- **Use in the video** (on by default): the photo is shown in the scene that talks
  about it, once. Switch it off and the photo only tells the writer what to write
  about.
- **Change it...** opens the Image editor on that photo; the picture you keep is
  used instead.
- Quick split puts each photo in the scene whose words match its sentence best,
  and spreads the rest evenly.
- When the video is saved, the photos are copied into its project, so it still
  works if you move or delete the originals.

Looking at photos is done on your PC by the Smart writer itself
([Qwen3-VL 4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF), see
[About the Smart writer](#about-the-smart-writer)). It takes about a second a
photo with a graphics card.

![Photos in New from text](docs/photos.png)

There are two writers:

| | Smart writer | Quick split |
|---|---|---|
| What it does | Rewrites and shortens your text to fit the length, opens with a hook, and picks search words for each scene | Keeps your words exactly as written, splits them into scenes, and guesses search words from each sentence |
| Speed | About 10 to 60 seconds | Instant |
| Needs | A one-time 3 GB download and 16 GB of RAM | Nothing |

If a text is too long for the length you chose, the Smart writer shortens it.
Quick split leaves out the least important sentences, lists them with a **Put
back** button, and offers the shortest length that keeps everything.

What the audience changes: the voice, the speaking pace and how short the scenes
are. The Smart writer is also told who it is writing for, but expect the wording
to change only a little between audiences.

### About the Smart writer

From 5.3 the Smart writer is [Qwen3-VL 4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF),
an open-source model (Apache 2.0 licence) that both writes and looks at pictures, run on
your PC by [llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT licence). It replaces
Qwen3 4B plus SmolVLM 500M: it describes photos far better and reads the exact words on
app screenshots.

- **Updating from 5.2 or older:** the installer has a box to download it (about 3 GB).
  Once it is in, the app asks once whether to delete the old writer. If you use
  [AI pictures](#ai-pictures-optional), keep it: the picture model uses Qwen3 4B to
  read your prompt (with Qwen3-VL in its place the pictures came out glitchy).

- **Private:** your text never leaves your computer. No account and no key.
- **One download:** 3 GB (the writer and its picture reader), saved in `%LOCALAPPDATA%\AIVideoStudio\models`. A
  cancelled download carries on from where it stopped. **Settings → Smart
  writer** shows its state and can download or repair it.
- **Memory:** it uses about 5 GB while it writes and gives it back straight
  after. If the PC is short of memory, too slow, or anything else goes wrong, the
  app uses Quick split and tells you why.
- **Graphics card:** turn on **Settings → Use the graphics card** to run it on a
  dedicated NVIDIA, AMD or Intel card instead of the processor. On an RTX 4060 a
  script takes about 3 seconds instead of about 20. A new install turns it on when
  the PC has graphics it can use (Intel and AMD graphics built into the processor
  count); an update keeps your choice. It needs about 3 GB of video memory, and
  goes back to the processor by itself if the card can't be used.
- **It can be wrong.** It is a small model. Read the script before you render:
  it sometimes changes a detail, such as "every workday" becoming "every day".

### Stock clips checked before the video

With the Smart writer downloaded, **Settings → Smart writer → Check stock clips**
looks at every stock clip a video will show, before anything is made:

- The writer reads what Pexels or Pixabay says the clip shows; a clear "no" (roast
  pork for "roast thermometer") is skipped at once.
- The photo model looks at the clip's preview picture, and the writer judges what
  it saw. A clip that shows something else is swapped for the next one, so you
  never see clips switching.
- After 4 clips with no fit the scene becomes an AI picture (at most 1 scene in
  10, if AI pictures are downloaded). Without AI pictures, one window before the
  video asks about those scenes: **Use this** or **Try the next clip**.
- A long line that shows two clips gets both checked. Clips you picked in the
  Storyboard are left alone.

It adds time before the video starts: on an RTX 4060 about 40 seconds for a 60
second video and about 3 minutes for a 3 minute one. On the processor it is about
4 times slower, so it is on by default only when the Smart writer uses the
graphics card. The models are small and still miss some clips.

## Writing a script

Every line starts with `Visual:` or `Voice:`, in pairs. `Visual:` is the Pexels
search; `Voice:` is what gets spoken over it. One pair is one scene.

```
Visual: frustrated person typing laptop
Voice: Did you know you are copying and pasting completely wrong on Windows?

Visual: hands on glowing keyboard
Voice: Press the Windows key and the letter V to unlock your clipboard history.
```

See [example_script.txt](example_script.txt) for a full worked example.

### Optional per-scene settings

Any scene can add these lines after its `Visual:`, in any order. Scripts without
them work exactly as before.

```
Visual: hard drive
Voice: Your PC is hoarding gigabytes of junk.
Duration: auto
Zoom: in

Visual: local:C:/Users/me/recordings/taskmgr.mp4
Voice: Here is the fix. Open Task Manager.
Duration: 4s
```

| Line | Values | If left out |
|---|---|---|
| `Duration:` | `auto`, or seconds like `4.5s`. A set duration is exact — a longer voice line is cut short, with a warning in the log. | `auto`: the scene lasts as long as its voice line, plus padding |
| `Padding:` | seconds like `0.5s` of pause after the voice line (ignored when `Duration:` is set) | the **Scene padding** setting |
| `Zoom:` | `in`, `out`, or `none` — a slow 1.0× → 1.1× Ken Burns zoom | a subtle zoom, stronger on photos and still footage |

| `Card:` | text drawn over the footage — see **Cards** below | no card |

A scene with no `Voice:` line is a silent shot and needs a `Duration:`, e.g. a
logo held for `Duration: 2s`.

When a voice line runs longer than 6 seconds and has no set duration, the scene
cuts between **two different clips** halfway through, to keep the pace up.
Scenes join with a short 0.3 s crossfade.

### Cards

Stock footage cannot show a keyboard shortcut or a figure, so a scene can put it
on screen with a `Card:` line. What you write picks the look:

<img src="docs/card.png" alt="A Win + V card over stock footage" width="240" align="right">

| You write | You get |
|---|---|
| `Card: Win + V` (parts joined by `+`) | keycaps, one per part |
| `Card: $120,000` or `Card: $120,000 \| after 30 years` | a big line, with a small one under it |
| `Card: Paste; Pick a length; Done` (parts split by `;`) | a list, the items appearing one by one |

Anything else is shown as a big title. The card pops in as its scene starts and
fades out as it ends, in the half of the frame the captions are not using, in
your caption colour.

**New from text** adds cards by itself when a line says to press keys ("Press
the Windows key and V") or is about a dollar amount, a percentage or a large
number. At most half the scenes get one. They arrive as `Card:` lines in the
script, so you can edit or delete them; **Settings → Add cards automatically**
turns this off.

### AI pictures (optional)

Stock sites have no clip of a clipboard history window or a robot holding your
product. The **AI pictures** tab in Settings can download an open-source image model
([Z-Image Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo)) that draws those
pictures on your own PC. Nothing is sent anywhere, and nothing is installed unless you
press **Download** there.

![The AI pictures tab](docs/aiimages.png)

- **What it runs on:**

  | Your PC | What to expect |
  |---|---|
  | A graphics card with about 8 GB of video memory | Best. A picture takes around 20 seconds on an RTX 4060. |
  | No graphics card, or one that can't make the picture | The app makes a smaller picture on the processor, which can take several minutes, and remembers that for next time. |

  Integrated graphics (the graphics built into many laptop processors) haven't been
  tested yet. A picture needs about 5 GB of free memory at full size, and the app makes
  a smaller one with less.
- **No stock footage key needed.** With AI pictures downloaded and no Pexels or Pixabay
  key, the app draws a picture for every scene. The welcome screen still offers to add a
  key; press **Skip for now**.
- **The download is about 4.2 GB**, once. It also uses the Smart writer's file.
- Ask for a picture in any script with `ai:` and a description:

  ```
  Visual: ai: a laptop screen showing a list of copied text, a hand on the keyboard
  Voice: Press the Windows key and V to open your clipboard history.
  ```

  The picture is made while the video is made and gets the same slow zoom as a photo.
- **New from text** writes the descriptions for you. Under **Use AI pictures for** choose
  the scenes stock footage can't show (the default), every scene, or only your own `ai:`
  lines. **Look** sets one style for the whole video.
- If a picture can't be made (not enough free memory, for example), that scene uses stock
  footage instead and the Log says why.

**Speed.** The **Speed** row in the AI pictures tab chooses the picture size: **Fast**
(384 x 672), **Balanced** (480 x 848) or **Best** (576 x 1024). Smaller pictures are made much
faster and enlarged to the video's size once, carefully, before the slow zoom. On a PC without
a graphics card the app starts on Fast, never goes above it on the processor, gives only the
first two scenes an AI picture by default, and before a long render says how long it will take
and offers to make two pictures and use them again. **Test speed** times a tiny picture a few
ways on the processor and keeps the fastest; **Copy results** puts the numbers on the clipboard.
**Settings → AI picture threads** sets the thread count by hand.
**Make pictures on** chooses where pictures are made: **Auto** (the graphics card, and the
processor if the card fails), **Graphics card** only (a scene whose picture fails uses a stock
clip), or **Processor** only.

You are responsible for what you ask it to draw and for how you use the pictures.

### Image editor: change, erase, remove the background

The **Image editor** page has three tools, and one habit for all of them: **paint first, then
act.** Open a photo, paint over a part of it with the brush (**Paint**, **Rub out**, **Brush
size**, **Clear**), and pick a tool:

- **Change:** type what the painted part should become and press **Change it**. Only that part
  changes; the rest of the photo stays exactly as it was. Name the thing: "make the car green"
  works, "make it green" may not. **Select all** paints the whole photo, to change all of it
  ("make it look old"). **How much** (Little, Some, A lot) sets how far it may go.
- **Erase:** paint over something and its shadow, and press **Erase**. It's gone in a few
  seconds. With AI pictures downloaded, a second version follows about 20 seconds later,
  touched up to look like a real photo; both stay in the row, so you can pick. Very big things
  (a third of the photo or more) can leave a smudge.
- **Remove background:** press **Remove** and the background goes. To fix it, brush on the
  result: **Paint** brings a part back, **Rub out** removes more. **Save as picture** keeps it
  see-through as a PNG; in a video or as a thumbnail layer it goes on white.

Every try stays in the row underneath, and **Try again** makes another version. **Save as
picture** saves it (Pictures folder by default), and **Use in a new video** opens Make new
video with it added as a photo. The same editor opens from **Change it...** on a photo in Make
new video, and from **Change with words...** on a thumbnail's background or picture (Undo puts
the old one back).

**What it needs:** Erase and Remove background work without a graphics card: about 3 and 7
seconds a photo on the processor. Their models (106 MB for Erase, 91 MB for Remove background)
are downloaded once: by the installer if **Download the AI photo tools now** is ticked (it is by
default), otherwise the editor asks the first time you use each one. After that they work
offline, and an update keeps them. Change, and Erase's touched-up version,
use the AI pictures model (see above): about 20 seconds with a graphics card, a few minutes
without one. Erase uses [LaMa](https://github.com/advimman/lama) and Remove background
[BiRefNet](https://github.com/ZhengPeng7/BiRefNet), both open source; see
`THIRD-PARTY-LICENSES.md`.

![The Image editor](docs/imageeditor.png)

### Drawn styles: Blackboard and Drawing

**Style** (next to the templates in Make new video, and in the Storyboard's **This video** box): **Blackboard** turns every scene
into white chalk lines on a dark board, like a teacher explaining; **Drawing** turns it into a
simple drawing with flat colours and dark outlines. Each scene draws itself on screen in its
first two seconds, then stays. The **Explainer** template uses Blackboard.

It is made from the picture each scene already has (a stock clip's middle frame, an AI
picture or your own image) with simple image maths, not AI, so it is quick on any PC: about
2 seconds a scene here, and the whole render is no slower than a normal one. Busy stock clips
make busy drawings; simple pictures make the best ones.

### Facts from Wikipedia

When you type an idea that asks for facts ("top 5...", "fastest...", "latest..."), the Smart
writer first reads the best matching Wikipedia pages and is told to use only what they say;
the window names the pages. Only the search words leave your PC. It is much better than the
model's own guesses, but not perfect (rankings and "newest" models can still come out
wrong), so read a fact video before posting it. **Settings → Look facts up on Wikipedia**
turns it off.

### Moving pictures (beta, graphics card only)

In the **AI pictures** tab in Settings, **Make AI pictures move** downloads Wan 2.2 TI2V 5B (8.5 GB, Apache
2.0), and **Which pictures move** turns an AI picture into a short moving clip instead of a
still with a slow zoom: the first AI scene of each video, or every AI scene. The picture is the
clip's first frame, so the scene still shows what you saw in the Storyboard; the clip plays
forward and then backward, so it fills a longer scene without a jump.

Measured on an RTX 4060 (8 GB): **about 1.5 minutes per clip**, 6.9 GB of graphics memory.
It needs a graphics card: on the processor it stays off, and the scene keeps its still
picture. If a clip can't be made, the still picture is used and the video is made anyway.

### My voice (beta, NVIDIA graphics card only)

**Settings → My voice → Make my voice**: read six sentences out loud, and the app speaks your
scripts in a voice like yours, made with KittenTTS 2 from about 27 seconds of your recording.
The first time it installs the **voice pack** (about 7 GB, about 15 minutes here: PyTorch for your graphics card and
the voice model), which can be stopped and carried on later, and removed again in the same
window. Then it plays a test line, and **My voice (beta)** appears in the voice list.

Measured on an RTX 4060 (8 GB): about 26 s to load once per video, then **about as long as the
speech itself** (20.8 s of speech in 20.7 s), 4.9 GB of graphics memory. It needs an NVIDIA card
with 6 GB or more: on the processor it is about 10 times slower than the video, so on other PCs
the button explains why it isn't available. In a test it sounded "about 70 percent" like the
person; a quiet room and your normal reading speed help most. Captions follow the words
closely but not exactly, because the timings are estimated. If a line can't be made, that line
uses the normal voice and the video is made anyway. Your recording stays on your PC.

### Show it on my PC (beta)

<p align="center">
  <img src="docs/tip.gif" width="270" alt="A tech-tip Short made by Show it on my PC: the app opens Settings, searches for Startup apps and points at the switches"><br>
  <em>A tip video recorded by the app itself: hook, Win + I, search, the page, then back.</em>
</p>

**Make new video → Windows tip**: type a Windows tip ("how to turn on night light") and press
**Record**. The app finds the page itself while it records: Settings' search box (with a
**Win + I** card), the taskbar's menu for Task Manager, or the Run box (**Win + R**) for
Control Panel pages and tools. Don't touch the mouse while it does; if you do, it opens the
page directly instead. A small box, left out of the recording, says what to click.

When the tip is a simple on/off switch (night light, dark mode, Game Mode...), the app asks
**"OK to change this?"** and only after **Yes** clicks the switch itself, then **switches it back
right after the recording and checks it**. It writes the switch down before clicking, so if the
app or the PC stops halfway, the next start puts it back. Switches that could cut you off or
need a restart (screen, network, mouse, accessibility, updates, accounts...) are never clicked
by the app: you click those, and the app walks you through switching them back. Your account
name, email and picture are hidden in the video. Admin pages (firewall, registry...) aren't
recorded.

### Your own footage and images

Start a `Visual:` with `local:` to use a file instead of stock footage — a screen
recording, your own b-roll, a screenshot or a photo:

```
Visual: local:C:/Users/me/Videos/demo.mp4
Visual: local:screenshots/settings.png
```

Videos: `.mp4 .mov .mkv .webm .avi .m4v` (their own sound is dropped).
Images: `.png .jpg .jpeg .webp .bmp`. A relative path is looked up in the folder
the video is being saved to. Every `local:` file is checked before anything is
downloaded, so a typo fails straight away.

### Background music

The app comes with eight public-domain tracks (CC0: free to use in any video, including
monetised ones, no credit needed). With the track set to **Auto (fits the video)**, the app
picks one by what the video is about: calm for tech and money, upbeat for motivation and
kids, dramatic for stories. Music is on by default for new installs.

Turn on **Settings → Background music** and pick a track. It plays at about 25%
volume in the pauses and dips to about 9% whenever the voice is speaking, easing
down just before each line and back up after. Drop tracks into
`Documents\AI Video Studio\Music` (**Open folder**), or **Browse** for any audio
file.

### Thumbnail, title, description and tags

After every render the app saves `name.thumbnail.jpg` beside the video: the sharpest
frame from a pause between lines (so no caption is in the way) with the title across it,
in the video's shape (720x1280 or 1280x720). The Render complete window has **Open
thumbnail**, and the project card shows it.

The Storyboard's **Thumbnail** tab (next to Setup and Log, or **Edit thumbnail** in the
Thumbnail box) is the thumbnail editor, before or after the video is made. It starts from the
automatic thumbnail and works in layers:

- **Background:** any scene's picture, or a picture from your PC, with blur, darken,
  brightness and contrast so the words stand out.
- **Text:** as many boxes as you like, with font, size, colour, outline, shadow, glow, a dark
  band behind, and tilt.
- **Draw:** brush, arrow, circle and box, in YouTube red or any colour.
- **Stickers:** 30 emoji and arrows, with an outline and a glow.
- **Photos:** search Pexels and Pixabay photos with your footage keys, or add a picture from
  your PC. A stock photo's credit is added to the video's credits file.

Drag a layer to move it (it snaps to the middle), drag its corners to resize it and the round
handle to turn it. Arrow keys nudge it, Delete removes it, Ctrl+Z and Ctrl+Y undo and redo.
**Save** keeps the thumbnail with the video's project: the Storyboard shows it and the video uses
it (a copy in the other shape gets the automatic one). **Reset to automatic** goes back to the one the app makes.

![The thumbnail editor](docs/thumbeditor.png)

The **Thumbnails** page in the sidebar lists every video's thumbnail, marked **Edited** or
**Automatic**. **Edit** opens the editor right there (**Back** returns to the list), with
pictures taken from the made video; **Start
over** begins from a plain background; **Save as picture** puts a copy wherever you want it.
Saving an edit of a video that is already made also replaces its `.thumbnail.jpg`, so it is
ready to upload without making the video again. **+ New 16:9 thumbnail** and **+ New 9:16
thumbnail** make free thumbnails that belong to no video, kept on the same page.

![The Thumbnails page](docs/thumbnails.png)

The same window shows a title, a short description and tags for posting, written by the
Smart writer from what the video says, each with a **Copy** button. They are also saved as
`name.upload.txt`. Without the Smart writer the first line is the title and the search
words are the tags. Nothing is uploaded or posted anywhere.

### Other languages

**Make it in another language** (on a project card, and in the window that opens when a video
is finished) makes a copy of the video in **Spanish, French, Italian, Portuguese (Brazil)** or
**Hindi**. The Smart writer translates the lines; the pictures, clips and cards stay; the voice
and the captions change to that language. The copy opens in the Storyboard first, because the
Smart writer is a small AI: its translations are understandable but have mistakes, so read the
lines (or have someone who speaks the language read them) before making the video. Each
language has its own voices in the voice list (Spanish, Italian, Portuguese and Hindi a female
and a male one, French a female one).

### Cuts on the beat and smart framing

**Settings → Cuts on the beat, smart framing** (on by default). With music on, each change
of scene moves to the nearest beat of the track (at most a quarter of a second, and never
before the line has been said). And when a wide clip is cut down for a Short, or the slow
zoom moves in, the frame heads toward the part of the picture with the most detail (a
person, hands, a screen) instead of always the middle.

### Sound effects

**Settings → Sound effects** (on by default): a short pop when a card appears, quiet under
the voice. The app makes these sounds itself, so there
is nothing to download and no licence to worry about.

### Start and end cards

**Settings → Start and end cards**: a 2-second card with your channel name before every
video, and one after it (default "Subscribe for more"). Both are off until you turn them on.
They are added when the video is made, not written into your script.

### Both shapes at once

**Make both shapes** on the Storyboard makes the video in its shape, then in the other one
(9:16 and 16:9), saved side by side as `name.mp4` and `name (16x9).mp4` and kept in the same
project. AI pictures are made again for the second shape.

### Voices

Pick a voice on the **Storyboard**, set its **Speed** (Slower, Normal, Faster: Slower suits
long videos), and press **▶ Preview Voice** to hear it
before rendering. All voices are free — no account or key needed.

The voices are spoken on your PC by [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M),
an open-source speech model (a one-time 0.4 GB download), so they work with no
internet. Up to version 3.7 the app used Microsoft Edge's online voices; that
service stopped answering in October 2026. The old voices are still there under
**Settings → Voice → Use Microsoft's online voices**, in case it comes back.

| Group | Voices | Delivery |
|---|---|---|
| Viral / Shorts | Max, Cole, Zoe, Mia (US) | fast and punchy, very short pauses |
| Tech / Short-Form Hype | Guy, Jenny, Steffan (US) | a bit faster and brighter, short pauses |
| Deep / Storyteller | Christopher, Eric, Roger (US) | a bit slower and lower, longer pauses |
| Professional / Tutorial | Aria, Andrew, Ava (US) | clear, even pace |
| Accents & Regional | Ryan, Sonia, William (UK) | natural pace |
| Classic (low quality) | the four voices from earlier versions | read exactly as before, no studio processing |

The first four groups get **studio processing**: natural breath pauses at
commas and full stops, then broadcast mastering — low-end warmth, compression
so every word is audible, and loudness set to −14 LUFS, the level YouTube
Shorts, Reels and TikTok play at.

### Two versions

Set **Versions** to `2` and the app renders the script twice: the same voice and
captions, different clips in every stock scene. They are saved as `name.mp4` and
`name (version 2).mp4`, each with its own subtitles and credits file, and the
Render complete window lets you play both. The voice is made once, so two
versions take well under twice as long as one.

### Video length

The Storyboard shows about how long your script will be next to **Length**, and updates as you
change it. It is an estimate: the voice paces every line a little differently.

Set **Length** to `15 s`, `30 s`, `60 s`, `3 min`, `5 min` or `10 min` to fit the video to that length. The
app adjusts the pauses between scenes first. If that is not enough, it speeds
the voice up or slows it down by at most 15%, keeping its pitch, and the
captions follow. A script that is far too long or too short is rendered as
close as it gets, and the Log tells you roughly how many words to cut or add.
Scenes with their own `Duration:` or `Padding:` line are left exactly as written.

### Long videos (3, 5 and 10 minutes)

Pick **3 min**, **5 min** or **10 min** in **How long?** (Make new video) or **Length** (the
Storyboard). The Smart writer first plans the video as parts, then writes one part at a
time: 3 to 10 parts of about 13 scenes, each with a title. The window shows "Writing part 3
of 6..."; **Cancel** keeps the parts already written. A 10 minute script took about 70
seconds on a desktop with an RTX 4060.

Each part starts with a `Chapter:` line in the script:

```
Visual: coffee farm hills
Voice: Coffee grows best on steep, rainy hillsides near the equator.
Chapter: Where coffee grows
```

- **Storyboard:** each chapter is a heading that folds open and shut (only the open one's
  scenes are shown, so 140 scenes stay quick), and the timeline names the chapters.
- **In the video:** each chapter's title is shown as a card on its first scene.
- **Upload text:** with three or more chapters, their times (`0:00 Where coffee grows`) are
  added under the description, which YouTube turns into chapters. They are also saved as
  `name.chapters.txt` beside the video.

A long video is made in parts of 20 scenes that are joined at the end, with the sound mixed
once for the whole video, so the music never restarts. Each scene's clip is opened only while
it is on screen: a 3 minute video peaked at about 2 GB of memory, a 10 minute one at 3 GB.
Making it takes a while: on that desktop a 3 minute video took about 8 minutes and a 10 minute
one about 22 minutes (both 1080p, with captions and music). Stock clips are searched 20 scenes ahead, not
all at once, so the sites' limits on searches aren't reached.

![A 10 minute video's Storyboard, in chapters](docs/longvideo.png)

### Stopping a render

While a video is rendering, the Render button becomes **Cancel**. The render
stops within a second or two and leaves no unfinished file behind.

### Captions

Captions are on by default: the words appear on screen as they are spoken, timed
from the voice itself, so they stay in sync without any setup. Change how they
look, or turn them off, in the **Captions** row on the Storyboard. Scenes without a `Voice:`
line have no captions.

The `.srt` file saved next to the video can be uploaded to YouTube as real
subtitles (**Subtitles → Upload file → With timing**).

### Footage credits

Next to each video the app writes `<name>.credits.txt`, listing the Pexels or
Pixabay creator and page for every stock clip used — handy for a YouTube
description.

![Script](docs/create.png)

## Picture stories

**Make new video → Template: Picture story.** Type an idea, and the app writes a story, draws
every scene in one look with the same main character, reads it out and makes a 9:16 video with
one big word on screen at a time. Made on your PC with the Smart writer and AI pictures.

- **4 story looks:** Anime film, Dark comic, Painted history and TV cartoon. The story's kind
  picks one; change it in the Storyboard's look picker.
- **The same main character** in every scene: say who the story is about, or let the writer
  describe them. **New pictures** draws them again.
- **60 s or 2 minutes.** A 2-minute story is planned as 20 events first, so something happens
  all the way through. Real-life only (on by default) keeps it to what could really happen.
  True stories with a Wikipedia page are kept to 60 s, so the facts stay right.
- **My own story:** tick it and say what **must happen** ("a police car chases the strange car
  through the city") and how it **ends** ("the driver was her brother, who came to warn her").
  A short line gets options and three small boxes (who, to whom, how), because the writer
  may guess wrong. Short, clear endings work best.
- **Written by a trained add-on** (from 5.6): the Smart writer gets a small add-on trained on
  story videos, downloaded once the first time you make a picture story (66 MB). Stories get
  real twists, dark endings stay dark, and about 1 in 3 scenes shows a place or a thing
  instead of the main character.
- **Picture quality** (Storyboard): Best (slow), Balanced (normal, the default with a graphics
  card) or Fast (fast but low res). Fast pictures are sharpened, Balanced ones a little.
  A 2-minute story took about 5.5 minutes at Balanced on an RTX 4060 in 5.5; 5.6 draws each
  picture about 40% faster and starts drawing while the voice is made.
- **Fewer pictures, a little slower voice** (a tick box under the templates): two lines share
  each picture and the voice reads a little slower, so the story keeps its length with half
  the pictures. On by default on laptops and PCs without a graphics card.
- The story is read in the Storyboard before it is made: change any line, the look or the
  quality there.

## 3D what-if videos

**Make new video → 3D what-if.** Type a what-if, or pick an example. The app looks up the
facts on Wikipedia (only the search words leave your PC), the Smart writer works out what would
happen **from those facts only**, and it is acted out in 3D by a presenter in one of 14 places:
home, elevator, street, outdoors, space, lab, inside the body, underwater, classroom, airplane,
arctic, desert, castle and hospital. Made on your PC.

- **Honest steps:** each step shows the facts under it. When the facts don't cover something,
  the step says so ("The facts don't say..."), and steps a fact checker isn't sure of are marked
  in yellow, so you can check them before making the video. A tick box can say those lines short.
- **Short or Long:** a short what-if is about a minute in 9:16. **Long (~5 min)** asks what the
  idea would do to 12 real things ("What about the atmosphere?"), each part with its own facts,
  and is made in **16:9** for YouTube by default (Tall 9:16 or Wide 16:9 under *Make the video*).
- **Moving 3D, not pictures:** the presenter points, walks, looks around and shrugs; the place
  moves too (fish, traffic, the moon's orbit, an asteroid hit); real trees, grass, flowers,
  mountains, cars and people walking by.
- **Textures:** some places use real textures from [Poly Haven](https://polyhaven.com) (CC0),
  downloaded only when a video needs them (a few MB each, at most 200 MB kept). **Change
  textures...** lets you pick any of 873 for each wall or floor, with previews.
- **Settings → 3D drawing:** Auto (the graphics card; a lighter look on built-in graphics),
  Graphics card full detail, or Built-in graphics light (saves battery). After a video the
  window says which chip drew it.
- **Written by a trained add-on:** the Smart writer gets a small what-if add-on (66 MB,
  downloaded once), trained on 990 what-if chains written only from Wikipedia facts.
- **Speed:** a 1-minute what-if renders in about 1.5 minutes on an RTX 4060 and about 3 minutes
  on Intel Iris Xe built-in graphics (measured); writing it takes about 25 s and 75 s.

## Tutorials

**New → Tutorial** (or **Make a tutorial** on Home). Show how you do something in any app,
and the app turns it into a tutorial: the camera zooms onto each click, a smooth cursor glides
between them, a label names each button, a line under the video says each step, and a voice
reads it, with quiet music and click sounds. 16:9 for YouTube or 9:16 for Shorts.

1. **Pick the app's window and press Analyze.** Before anything is recorded, the app checks
   that this PC can record it, that it's on screen, how many of its buttons Windows can name,
   what private details it will hide (your account's name and picture), and whether the app runs
   as administrator (Windows then doesn't let other apps read it). Problems are said here, not
   after you did your steps.
2. **Record:** after a 3-2-1, do your steps at your own pace, then press **Stop** in the small
   box at the top (left out of the video) or **Ctrl + Shift + F9**. Pauses and wandering are cut;
   each click and what it does play at real speed. Your steps, written in the box or suggested by
   the Smart writer (**Suggest the steps**: check them, it can be wrong), show as a checklist
   that ticks off as you click.
3. **Or Do it for me:** write the steps ("Insert → Shapes → Rectangle, drag on the slide, Shape
   Format → Shape Fill → Orange"; arrows join a menu and the pick in it, commas part the steps).
   The app moves the cursor onto each button and asks first (**Yes / I'll do it / Stop**, or
   **Ctrl + Shift + Y / N**, which keep the app's menus open). It clicks **only when it is sure**:
   the exact name Windows gives the button, and only one such button. A similar name, several
   matches, a button found only in the picture, or a click that didn't do what it should (a menu
   didn't open, a pick left its menu open) is handed to you, with the reason. It never types, and
   never works in windows run as administrator or in security and sign-in windows.
4. **Check the steps** (each line can be changed or the step deleted; names read from a picture
   are marked "check the name"), pick the shape, the cursor (Glide, or your Real path smoothed),
   voice and music, and press **Make tutorial**. About 40 seconds for a 15 second tutorial here.

What stays private: only the recorded app and its own menus are shown (the rest of the screen
is left out); your account's name and picture are hidden; another program's window popping up
over the app (a notification) is left out, the video showing the moment before; the typed
letters are never kept, only that you typed; the raw recording is deleted when the window
closes. The colours follow the recorded app (PowerPoint's orange, a light app's light labels).

Button names come from Windows (UI Automation, and MSAA for classic apps such as Notepad++),
and from the Smart writer's picture reading where an app names nothing (some apps built with
Flutter or game engines): expect to check more names there, and more steps handed to you.

## Promo videos

On Home, press **Make a promo** (or **New → Promo video**). It makes a 15 to 25 second
launch video for your own app or website.

1. **Your app:** pick the project's folder or its README, or paste a GitHub link
   (`github.com/you/your-app`). Its README pictures, screenshots and logo are found for
   you; add your own screenshots too. The app never reads `.env` files, keys or `.git`,
   and leaves out lines that look like a password or key.
2. **The lines:** press **Fill in with the Smart writer** and it writes the first line and
   three features from the README, each one checked against the README's own words. Change
   any line you like.
3. **Tone, shape and length:** seven tones (from calm to loud), 16:9, 9:16 or 1:1, and
   music picked to fit the tone, with cuts and sound effects on its beat. Sliders set the
   video and effects volume.
4. Press **Make promo video**. You get the MP4, a poster picture and a short text to post
   with it (**Copy text**). Nothing is posted for you.

The frames are drawn by a browser the app starts in the background: Microsoft Edge, Google
Chrome, Brave, Chromium or Vivaldi, whichever is on the PC. With none of them, it uses
Windows' own WebView2 in a small off-screen window. It all runs offline; only a GitHub link
needs the internet, to read that project's README and pictures (kept for a while, so a
second try doesn't ask GitHub again).

## Options

Shape (aspect ratio), voice, length, captions and the AI picture look are set per video
on the **Storyboard**; the rest are in **Settings**.

| Setting | Choices |
|---|---|
| Aspect ratio | `9:16` for Shorts / TikTok / Reels, `16:9` for YouTube |
| Resolution | `1080p` (8000k bitrate) or `720p` (5000k) |
| Scene padding | `0s`, `0.25s` (default), `0.5s` or `1s` of pause after each voice line |
| Voice | 20 free neural voices that run on your PC — see **Voices** below |
| Length | `Auto` (default), or fit to `15 s`, `30 s`, `60 s`, `3 min`, `5 min` or `10 min` — see **Video length** and **Long videos** below |
| Versions | `1` (default) or `2`: the same video twice, with different clips |
| Saving | **Ask where to save each video** (default): a Save window opens for every render, like a browser download. Off: videos go to the default path and are numbered `name (2).mp4`, `name (3).mp4`… so none is overwritten |
| Captions | On or off. Style: `Highlight`, `One word` or `Plain`. Size: `Small`, `Medium`, `Large`. Highlight: yellow, green, cyan, pink, white or black. Position: `Lower`, `Center` or `Top` |
| Background music | On or off, with any track; ducks under the voice automatically |
| Theme | Dark or light, with a Mica backdrop on Windows 11 |

Output size follows both settings: 9:16 at 1080p is 1080×1920, 16:9 at 720p is
1280×720, and so on.

## Where things go

| | |
|---|---|
| Settings | `%APPDATA%\AIVideoStudio\settings.json` |
| API keys | Windows Credential Manager, under `AIVideoStudio/...` |
| Promo videos | Wherever you choose in the Save window, with a `.jpg` poster next to it |
| My videos | `%APPDATA%\AIVideoStudio\projects`: script, settings, thumbnail and AI pictures of each video (about 1 MB a picture). The videos themselves stay where you saved them |
| Free thumbnails | `%APPDATA%\AIVideoStudio\thumbnails`: one folder each, with the pictures used in it |
| Rendered video | Wherever you choose in the Save window; it opens in your Videos folder the first time. An existing video is only replaced if you confirm it |
| Footage credits | `<video name>.credits.txt`, next to the video |
| Subtitles | `<video name>.srt`, next to the video (when captions are on) |
| Thumbnail | `<video name>.thumbnail.jpg`, next to the video |
| Title, description, tags | `<video name>.upload.txt`, next to the video |
| Your music | `Documents\AI Video Studio\Music` |
| Log file | `%APPDATA%\AIVideoStudio\logs\app.log`. It stays on your PC |
| Search cache | `%APPDATA%\AIVideoStudio\cache`, kept for 24 hours (Pixabay's terms require it) |
| Temporary clips | `%TEMP%\AIVideoStudio`, deleted after each render |

## If the video can't be saved

If the folder you chose refuses the file, the app does not lose the render. It
saves the video to your Videos folder, then Desktop, then Downloads, then a temp
folder, and the Log says which one it used.

The usual cause on school and work PCs is Windows **Controlled folder access**
(ransomware protection), which blocks unknown programs from writing to Videos,
Documents and Desktop, and makes Save windows answer "file not found". Saving to
Downloads or another folder works, or an administrator can allow the app under
**Windows Security → Virus & threat protection → Ransomware protection**.

## Reporting a problem

When a render fails, the error window has a **Report this** button, and
**Settings → Help & about → Report a problem** works at any time. Both open a report you can
read and edit before anything happens: the app version, your Windows version,
a few settings, the error, and the last lines of the log. API keys, your Windows
user name and the spoken lines of your script are removed first.

Nothing is sent by the app. **Open GitHub issue** opens a prefilled issue in
your browser for you to submit, and **Copy to clipboard** lets you paste the
report anywhere else.

## Needs an internet connection

Stock footage (Pexels, Pixabay) comes from the network. Your own `local:` files,
the rendering, the voice and the Smart writer are local; the voice and the Smart
writer only need the internet once, for their downloads.

## AI Script Generation Prompt

You can use ChatGPT, Claude, or Gemini to automatically write scripts formatted specifically for this app. Copy and paste the prompt template below into your AI of choice:

---

> **Prompt:**
>
> "You are an expert short-form video scriptwriter for TikTok and YouTube Shorts.
>
> I need a 45-second high-retention script about: **[INSERT TOPIC HERE]**
>
> Strict Formatting Rules:
> 1. Output ONLY pairs of lines starting with `Visual:` and `Voice:`.
> 2. Do NOT include scene numbers, timestamps, markdown asterisks, or extra conversational text.
> 3. `Visual:` must contain 2 to 4 simple, searchable stock video keywords that can be found on Pexels (e.g., 'typing on laptop keyboard', 'neon lightning bolt', 'frustrated person at computer').
> 4. `Voice:` must contain punchy, engaging spoken dialogue (no emojis, no stage directions).
> 5. Create 6 to 8 scene pairs (roughly 100-120 words total).
>
> Example output format:
> Visual: slow broken laptop
> Voice: Is your computer taking forever to start up?
>
> Visual: hands typing on keyboard
> Voice: Here is a simple setting tweak to fix it in seconds."

---

### How to use:
1. Replace `[INSERT TOPIC HERE]` with your video idea (e.g., *'3 hidden iPhone camera features'* or *'How to clear cache on Windows'*).
2. Copy the AI's exact text output.
3. Paste it directly into the **Script editor**'s box (Settings → Advanced) and click **Make video**!

## Run from source

Needs **Python 3.10+**. FFmpeg comes from `imageio-ffmpeg`, so you do not need to
install it separately or add it to PATH.

```bash
git clone https://github.com/bodrumundenizi-beep/free-ai-video-generator.git
cd free-ai-video-generator
pip install -r requirements.txt
pip install --no-deps -r requirements-moviepy.txt
python src/ai_video_studio.py
```

The Smart writer also needs llama.cpp, the program that runs its model. This
fetches the pinned, checksum-verified Windows build into `vendor/llama/`:

```bash
python packaging/fetch_llama.py
```

Without it the app still runs and uses Quick split.

## Build the installer yourself

```bash
pip install -r requirements.txt -r requirements-build.txt
pip install --no-deps -r requirements-moviepy.txt
python -m pytest
python packaging/make_icon.py
python packaging/fetch_llama.py
python packaging/fetch_espeak.py
python packaging/fetch_birefnet.py
python packaging/fetch_lama.py
pyinstaller --noconfirm --clean packaging/ai_video_studio.spec
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" /DMyAppVersion=5.7.0 packaging\installer.iss
```

That is where Inno Setup goes when installed for one user; installed for everyone, it is
`C:\Program Files (x86)\Inno Setup 6\ISCC.exe`.

To time renders on your own PC: `python -m vidgen.bench --runs 3` from `src`, or
`AIVideoStudio.exe --bench` in the installed app (the report lands on the Desktop).

Releases are built automatically by GitHub Actions when a `v*` tag is pushed.

![Log](docs/log.png)

## Code signing policy

The Windows builds are **not code-signed**, so Windows shows a SmartScreen
warning the first time you run them (see [Download](#download) for how to get
past it and how to check the file's SHA-256 hash). The project has applied to
the [SignPath Foundation](https://signpath.org/) for free open-source code
signing, which wants a more widely known project first; it will apply again later.

- **Builds:** every release is built from this repository by GitHub Actions
  ([release workflow](.github/workflows/release.yml)); nothing is built or
  uploaded by hand.
- **Committers, reviewers and approvers:** the repository owner,
  [@bodrumundenizi-beep](https://github.com/bodrumundenizi-beep).

### Privacy

This program does not collect or send any personal data. It connects to other
systems only to do what you ask of it: Pexels and Pixabay to search for and
download stock footage (using your own API keys). The voiceover is made on your
PC; only if you turn on **Use Microsoft's online voices** is your script text sent
to Microsoft Edge's online text-to-speech. On startup it
also asks GitHub for this project's latest version number, to tell you about
updates; that request contains nothing about you, and you can turn it off under
**Settings → Updates**. With that same switch on, the first start of a new install or
update downloads one tiny file from this version's GitHub release (`app-data-1.bin` for
an install, `app-data-2.bin` for an update), once. GitHub counts downloads, so this counts
installs; nothing else is sent. An update is only downloaded when you press **Update
now**; it comes from this project's GitHub releases and is checked against the
SHA-256 published with the release before it is run. Settings and API keys stay
on your computer.

The Smart writer runs entirely on your computer. Text you paste into **New from
text** is not sent anywhere. The only connection it makes is the one-time
download of the model file from Hugging Face.

The app keeps a log file on your PC to help with problems. It is never sent
anywhere by the app; a problem report quotes from it only when you choose to
send one, and you see the text first.

## Licence

MIT — see [LICENSE](LICENSE).

The released builds redistribute several third-party components under their own
licences, including an LGPL library and a GPL FFmpeg binary. See
[THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md).
