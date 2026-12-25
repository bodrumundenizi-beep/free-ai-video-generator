# AI Video Studio

**[Download for Windows](https://github.com/bodrumundenizi-beep/free-ai-video-generator/releases/latest)** · [Website](https://freeaivideostudio.com/)

Turn an idea, a text, a what-if or a screen recording into a finished video on your Windows PC.
The Smart writer, the voices and the AI pictures run on your computer: no account, no key, nothing
sent anywhere. Stock footage needs one free key from Pexels or Pixabay.

**Jump to:** [Features](#features) · [Download](#download) · [Quick start](#quick-start) · [3D what-if videos](#3d-what-if-videos) · [Explain a topic](#explain-a-topic) · [How it works](#how-it-works) · [Slow PCs](#slow-pcs) · [Privacy](#privacy) · [Build from source](#run-from-source)

<p align="center">
  <img src="docs/promo.gif" width="560" alt="A promo video of AI Video Studio, made by its own Promo video feature"><br>
  <em>A promo of AI Video Studio, made by the app's own Promo video feature.</em>
</p>

## Features

**Make a video from…**

| | |
|---|---|
| **A what-if** | The app reads the facts on Wikipedia, works out what would happen from those facts only, and acts it out in 3D, in one of 85 real photo places or 14 built ones. [More](#3d-what-if-videos) |
| **A question** | Explain a topic: a 3D presenter explains it step by step on a whiteboard, from facts on Wikipedia and Wiktionary. [More](#explain-a-topic) |
| **An idea** | Picture stories: a narrated story with every scene drawn in one look, with the same main character. [More](#picture-stories) |
| **A text or a topic** | Paste an article, a tip or your notes and get a script and a video. A built-in open-source AI writes it on your PC. [More](#new-from-text) |
| **Your photos** | Add up to 10 photos; the app sees what is in each one and writes the script around them. [More](#your-photos) |
| **A screen recording** | Show how you do something in any app and it becomes a tutorial, with zooms, a smooth cursor, labels, a voice and music. [More](#tutorials) |
| **Your own app or website** | A 15 to 25 second launch video from its folder, README or GitHub link. [More](#promo-videos) |
| **A script you write** | `Visual:` and `Voice:` lines, with your own files if you like. [More](#writing-a-script) |

**Edit and keep**

| | |
|---|---|
| **Storyboard** | The video as a card per scene. Change a line, swap a clip, make another AI picture, reorder scenes, hear any line, drag a timeline. [More](#storyboard) |
| **Tell it what to change** | Type "make it shorter" or "more exciting start" and the writer rewrites the script. You see what changed before anything is rendered. [More](#tell-it-what-to-change) |
| **My videos and Dashboard** | Every video is kept as a project you can open, change, copy in the other shape or voice, or search. [More](#my-videos) |
| **Thumbnail editor** | Text, arrows, circles, stickers and stock photos, in layers. Every video also gets a title, description and tags to copy. [More](#thumbnail-title-description-and-tags) |
| **Templates and batches** | Tech tip, Story, Top 5, Motivation, or up to 20 videos in one go. |

**Pictures, voice and sound**

| | |
|---|---|
| **Stock footage** | Pexels or Pixabay clips chosen by how well they fit the scene. With the Smart writer, each clip is looked at before the video is made. |
| **AI pictures** (optional) | An open-source image model on your PC draws what stock footage can't show. [More](#ai-pictures-optional) |
| **Drawn styles** | Blackboard chalk or flat-colour drawing, each scene drawn on screen. [More](#drawn-styles-blackboard-and-drawing) |
| **Image editor** | Change a painted part with words, erase it, or remove the background, all on your PC. [More](#image-editor) |
| **20 voices** | Natural male and female voices from an open-source speech model that runs offline, with studio processing. [More](#voices) |
| **Captions** | The spoken words burned in, the word being said highlighted, plus an `.srt` file. [More](#captions) |
| **Music and sound effects** | Eight public-domain tracks picked by mood, ducking under the voice. [More](#background-music) |
| **Other languages** | The same video in Spanish, French, Italian, Portuguese or Hindi. [More](#other-languages) |
| **Moving pictures** (beta) and **My voice** (beta) | An AI picture becomes a short clip; the app speaks in a voice like yours. Both need a graphics card. |

**Format:** 9:16 for Shorts, TikTok and Reels, or 16:9 for YouTube, at 1080p or 720p, with the length fitted to 15 s, 30 s, 60 s, 3, 5 or 10 minutes.

## Download

Get the latest [release](../../releases/latest):

| | |
|---|---|
| **`AIVideoStudio-x.y.z-setup.exe`** | Normal install. Adds a Start menu entry and an uninstaller. Installs for your user only, so it never asks for administrator rights. |
| **`AIVideoStudio-x.y.z-portable.zip`** | No install. Unzip anywhere and run `AIVideoStudio.exe`. |

No Python, no pip, no separate FFmpeg: everything is in the download.

**The AI models are a separate download of about 3.3 GB:** the voice (0.35 GB) and the Smart writer
(3 GB). The installer fetches both during setup, and also the 0.2 GB AI photo tools for the Image
editor if you leave its box ticked. The portable version fetches the voice the first time you make a
video and the Smart writer the first time you use **New from text**. The 3D what-if fact checker
(0.3 GB) is fetched by the installer too; otherwise the app fetches it the first time a what-if is
checked. Everything is downloaded once and kept when
you update.

**Updating:** the app tells you when a newer version is out. Press **Update now**: it downloads the
new version, checks it, puts it over the old one and reopens. This works for the installed version
and the portable one (unless its folder is somewhere Windows won't let it write, such as Program
Files). Your settings, API keys, projects and the Smart writer are kept.

### System requirements

| | Needs |
|---|---|
| **Windows** | 10 or 11, 64-bit |
| **Memory (RAM)** | 16 GB. The Smart writer uses about 5 GB while it writes; if the PC is short of memory, the app uses Quick split instead. |
| **Disk** | About 3.6 GB: the app (0.3 GB) and its AI models (3.3 GB). The AI photo tools and the fact checker add about 0.5 GB, AI pictures 4.2 GB. |
| **Graphics card** | Not needed. It only speeds up the optional extras: AI pictures, Moving pictures and My voice. |

### Windows will warn you the first time

These builds are not code-signed, because a signing certificate costs several hundred dollars a year.
Free open-source signing (the [SignPath Foundation](https://signpath.org/)) asks for a more widely
known project first, so the plan is to apply again later. Until then, SmartScreen shows **"Windows
protected your PC"**, where the only obvious button is *Don't run*. Click **More info** → **Run anyway**.

To confirm you have the real file, check its hash against `SHA256SUMS.txt` on the release page:

```powershell
Get-FileHash .\AIVideoStudio-5.8.0-setup.exe -Algorithm SHA256
```

<details>
<summary>Updating from 5.2 or older</summary>

- The installer has a box to download the new Smart writer (about 3 GB). Once it is in, the app asks
  once whether to delete the old writer. If you use [AI pictures](#ai-pictures-optional), keep it:
  the picture model uses Qwen3 4B to read your prompt (with the new writer in its place the pictures
  came out glitchy).
- API keys move to Windows Credential Manager by themselves.
- Videos made with versions before 4.2 are not listed under My videos: their scripts were not saved.

</details>

## Quick start

1. On **Create**, pick **Classic video**, paste your text and press **Make video**.
2. Check the three answers the app suggests (who it is for, how long, where it will be posted) and
   press **Write script**, then **Use this script**.
3. The **Storyboard** opens: one card per scene, with its picture and its line. Change what you
   don't like, then press **Make video**.

Switch on **Make it straight away** under Options to skip step 3.

![Create: every kind of video the app makes](docs/create-page.png)

Everything happens in one window. Each kind of video is a page of its own, and the **+** at the top opens
another tab, so you can prepare the next video while one is being made.

![Home](docs/home.png)

**Templates:** under Options, pick **Tech tip**, **Story**, **Top 5** or **Motivation** and the
questions in step 2 come already answered. **Top 5** also writes the video as a countdown.

**Several at once** (Create → More): paste one text or topic per block, with an empty line between them, and press
**Start**. Each becomes its own script and video and its own card on My videos. Up to 20 at a time.

### First run

A short four-screen tour shows how the app is used. **Settings → Help & about → Show the tour**
brings it back.

The app needs **one free stock footage key**, from either [Pixabay](https://pixabay.com/api/docs/) or
[Pexels](https://www.pexels.com/api/). One of the two is enough. The **Welcome** page walks you
through it: choose a site, open its page, copy your key, paste it in and press **Test key**. Reopen it
from **Settings → Help & about → Setup guide**.

With both keys set, the app searches both and gives each scene the clip that fits best (**Settings →
Footage keys → With both keys** can ask one site first). Scripts that only use your own files need
no key. **No key at all?** If you have downloaded [AI pictures](#ai-pictures-optional), the app draws
a picture for every scene and never asks for a key.

Keys are kept in **Windows Credential Manager** (under `AIVideoStudio/...`), not in the settings
file, and uninstalling removes them.

![Settings](docs/settings.png)

![Dashboard](docs/dashboard.png)

## 3D what-if videos

**Create → 3D what-if.** Type a what-if ("What if an asteroid hit the Earth?"), or pick an
example. The app looks up the facts on Wikipedia, the Smart writer works out what would happen
**from those facts only**, and a presenter acts it out in 3D. Made on your PC; only the search words
leave it.

- **85 real places:** a beach, a train station, a café, a volcano, a busy street and more, from real
  360° photos, with 3D objects and the photo's own light. The story's words pick the place, or you do.
  Each is a few MB, downloaded the first time a video needs it. The 14 places built by hand (space,
  inside the body, underwater...) are there too, and are used when a photo place can't be downloaded.
- **Realistic people** from Microsoft's Rocketbox library, with real recorded movements. Nobody is
  shown where people can't be, such as in space or inside the body.

- **Honest steps:** each step shows the facts under it. When the facts don't cover something, the
  step says so ("The facts don't say..."), and steps a fact checker isn't sure of are marked yellow,
  so you can check them before making the video. A tick box can say those lines short.
- **Short or Long:** a short what-if is about a minute in 9:16. **Long (~5 min)** asks what the idea
  would do to 12 real things ("What about the atmosphere?"), each part with its own facts, in 16:9
  by default (Tall 9:16 or Wide 16:9 under *Make the video*).
- **Things happen:** sunset, night, lights going out, a smoke alarm, a crowd, an earthquake, traffic,
  fish, an asteroid hit, when the story calls for them.
- **Textures:** some places use real textures from [Poly Haven](https://polyhaven.com) (CC0),
  downloaded only when a video needs them (a few MB each, at most 200 MB kept). **Change
  textures...** lets you pick any of 873 for each wall or floor, with previews.
- **Written by a trained add-on:** the Smart writer gets a small what-if add-on (66 MB, downloaded
  once), trained on 990 what-if chains written only from Wikipedia facts.
- **Speed:** a 1-minute what-if renders in about 1.5 minutes on an RTX 4060 and about 3 minutes on
  Intel Iris Xe built-in graphics (measured); writing it takes about 25 s and 75 s.

**Settings → 3D drawing:** *Auto* (the graphics card; a lighter look on built-in graphics),
*Graphics card full detail*, or *Built-in graphics light* (saves battery). It is on the **Smart writer**
page of Settings. After a video, the app says which chip drew it.

## Explain a topic

**Create → Explain a topic.** Ask about anything ("Why is the sky blue?"). The app reads Wikipedia and
Wiktionary, and a 3D presenter explains it step by step, writing the key words on a real whiteboard.

![Explain a topic: the steps and the facts they rest on](docs/explain.png)

- **Only from the facts:** each step shows the facts it rests on, and steps the fact checker isn't sure
  of are yellow. The writer is a small AI model, so read the steps before you make the video.
- **Checked sums:** a calculation is worked out by the app before it goes on the board; a wrong one is
  left off.
- **Credits:** the lecture room's photo is CC BY-SA 4.0. The app says so and gives you the credit line to
  paste into your video's description.
- **Speed:** on a laptop with Intel Iris Xe built-in graphics, a 1-minute explanation took 63 s to write
  and 146 s to make (measured).

## Picture stories

**Create → Picture story.** Type an idea, and the app writes a story, draws every
scene in one look with the same main character, reads it out and makes a 9:16 video with one big
word on screen at a time. Made on your PC with the Smart writer and AI pictures.

- **4 story looks:** Anime film, Dark comic, Painted history and TV cartoon. The story's kind picks
  one; change it in the Storyboard's look picker.
- **The same main character** in every scene: say who the story is about, or let the writer describe
  them. **New pictures** draws them again.
- **60 s or 2 minutes.** A 2-minute story is planned as 20 events first, so something happens all
  the way through. *Real-life only* (on by default) keeps it to what could really happen. True
  stories with a Wikipedia page are kept to 60 s, so the facts stay right.
- **My own story:** tick it and say what **must happen** ("a police car chases the strange car
  through the city") and how it **ends** ("the driver was her brother, who came to warn her"). Short,
  clear endings work best. A short line gets options and three small boxes (who, to whom, how),
  because the writer may guess wrong.
- **Written by a trained add-on:** a small add-on trained on story videos (66 MB, downloaded once the
  first time you make a picture story). Stories get real twists, dark endings stay dark, and about 1
  in 3 scenes shows a place or a thing instead of the main character.
- **Picture quality** (Storyboard): Best (slow), Balanced (the default with a graphics card) or Fast
  (fast but low resolution). A 2-minute story took about 5.5 minutes at Balanced on an RTX 4060; the
  current version draws each picture about 40% faster and starts drawing while the voice is made.
- **Fewer pictures, a little slower voice** (a switch under Options): two lines share each
  picture and the voice reads a little slower, so the story keeps its length with half the pictures.
  On by default on laptops and PCs without a graphics card.
- Read the story in the Storyboard before it is made: change any line, the look or the quality there.

## Tutorials

**Create → Tutorial.** Show how you do something in any app. The camera
zooms onto each click, a smooth cursor glides between them, a label names each button, a line under
the video says each step, and a voice reads it, with quiet music and click sounds. 16:9 for YouTube
or 9:16 for Shorts.

1. **Pick the app's window and press Analyze.** Before anything is recorded, the app checks that this
   PC can record it, that it's on screen, how many of its buttons Windows can name, what private
   details it will hide (your account's name and picture), and whether the app runs as administrator
   (Windows then doesn't let other apps read it). Problems are said here, not after you did your steps.
2. **Record:** after a 3-2-1, do your steps at your own pace, then press **Stop** on the small bar at
   the top (left out of the video) or **Ctrl + Shift + F9**. Pauses and wandering are cut; each click
   and what it does play at real speed. Your steps, written in the box or suggested by the Smart
   writer (**Suggest the steps**: check them, it can be wrong), show as a checklist that ticks off as
   you click.
3. **Or Do it for me:** write the steps ("Insert → Shapes → Rectangle, drag on the slide, Shape Format
   → Shape Fill → Orange"; arrows join a menu and the pick in it, commas part the steps). The app
   moves the cursor onto each button and asks first (**Click it / I'll do it / Stop**, or **Ctrl + Shift +
   Y / N**, which keep the app's menus open). It clicks **only when it is sure**: the exact name
   Windows gives the button, and only one such button. A similar name, several matches, a button
   found only in the picture, or a click that didn't do what it should is handed to you, with the
   reason. It never types, and never works in windows run as administrator or in security and
   sign-in windows.
4. **Check the steps** (each line can be changed or deleted; names read from a picture are marked
   "check the name"), pick the shape, the cursor (Glide, or your Real path smoothed), voice and
   music, and press **Make tutorial**. About 40 seconds for a 15 second tutorial.

**What stays private:** only the recorded app and its own menus are shown; your account's name and
picture are hidden; another program's window popping up over the app (a notification) is left out;
the typed letters are never kept, only that you typed; the raw recording is deleted when you
are done. Button names come from Windows (UI Automation, and MSAA for classic apps such as Notepad++)
and from the Smart writer's picture reading where an app names nothing (some Flutter or game-engine
apps): expect to check more names there.

<details>
<summary>Show it on my PC (beta): a Windows tip recorded by the app</summary>

<p align="center">
  <img src="docs/tip.gif" width="270" alt="A tech-tip Short made by Show it on my PC: the app opens Settings, searches for Startup apps and points at the switches"><br>
  <em>A tip video recorded by the app itself: hook, Win + I, search, the page, then back.</em>
</p>

**Create → Windows tip**: type a Windows tip ("how to turn on night light") and press
**Record**. The app finds the page itself while it records: Settings' search box (with a **Win + I**
card), the taskbar's menu for Task Manager, or the Run box (**Win + R**) for Control Panel pages and
tools. Don't touch the mouse while it does; if you do, it opens the page directly instead. A small
bar, left out of the recording, says what to click.

When the tip is a simple on/off switch (night light, dark mode, Game Mode...), the app asks **"OK to
change this?"** and only after **Yes** clicks the switch itself, then **switches it back right after
the recording and checks it**. It writes the switch down before clicking, so if the app or the PC
stops halfway, the next start puts it back. Switches that could cut you off or need a restart
(screen, network, mouse, accessibility, updates, accounts...) are never clicked by the app: you click
those, and the app walks you through switching them back. Your account name, email and picture are
hidden in the video. Admin pages (firewall, registry...) aren't recorded.

</details>

## Promo videos

On Home, press **Make a promo** (or **New → Promo video**). It makes a 15 to 25 second launch video
for your own app or website.

1. **Your app:** pick the project's folder or its README, or paste a GitHub link
   (`github.com/you/your-app`). Its README pictures, screenshots and logo are found for you; add your
   own too. The app never reads `.env` files, keys or `.git`, and leaves out lines that look like a
   password or key.
2. **The lines:** press **Fill in with the Smart writer** and it writes the first line and three
   features from the README, each one checked against the README's own words. Change any line.
3. **Tone, shape and length:** seven tones (from calm to loud), 16:9, 9:16 or 1:1, and music picked
   to fit the tone, with cuts and sound effects on its beat. Sliders set the video and effects volume.
4. Press **Make promo video**. You get the MP4, a poster picture and a short text to post with it
   (**Copy text**). Nothing is posted for you.

The frames are drawn by a browser the app starts in the background: Microsoft Edge, Google Chrome,
Brave, Chromium or Vivaldi, whichever is on the PC. With none of them, it uses Windows' own WebView2
in a small off-screen window. It all runs offline; only a GitHub link needs the internet, to read that
project's README and pictures (kept for a while, so a second try doesn't ask GitHub again).

## New from text

You don't have to write the script format by hand. Paste your text in **Create → Classic video**, or
press **New from text** on the Script editor (Settings → Advanced).

**An idea works too.** Type a short request such as "write a scary story about being followed at
night" or "make a video about black holes", and the Smart writer writes it from scratch; for a story,
something happens in every scene (a start, rising tension, a turn, an ending). A pasted text is
rewritten as before.

1. **Paste your text** and press **Analyse**. Any plain text works: notes, an article, a list.
2. **Check the answers.** The app picks who the video is for (what it is about, the age group), how
   long it should be and its shape. You also choose where it will be posted. Change anything that
   isn't right.
3. **Write script.** Read the result, press **Write again** for a different version, then **Use this
   script** to put it in the editor.

![Classic video: paste a text, pick a template and a style](docs/newfromtext.png)

| | Smart writer | Quick split |
|---|---|---|
| What it does | Rewrites and shortens your text to fit the length, opens with a hook, and picks search words for each scene | Keeps your words exactly as written, splits them into scenes, and guesses search words from each sentence |
| Speed | About 10 to 60 seconds | Instant |
| Needs | A one-time 3 GB download and 16 GB of RAM | Nothing |

If a text is too long for the length you chose, the Smart writer shortens it. Quick split leaves out
the least important sentences, lists them with a **Put back** button, and offers the shortest length
that keeps everything. The audience changes the voice, the speaking pace and how short the scenes
are; the wording changes only a little.

### Your photos

Press **+ Add photos** under the text to add up to 10 photos (`.png .jpg .jpeg .webp .bmp`). When you
press **Analyse**, the Smart writer looks at each one and writes a sentence about what is in it ("A
red tractor is driving through a field of green wheat"). Fix the sentence if it's wrong, or type your
own.

- **Use in the video** (on by default): the photo is shown once, in the scene that talks about it.
  Switch it off and the photo only tells the writer what to write about.
- **Change it...** opens the Image editor on that photo; the picture you keep is used instead.
- Quick split puts each photo in the scene whose words match its sentence best, and spreads the rest.
- When the video is saved, the photos are copied into its project, so it still works if you move or
  delete the originals.

Looking at photos is done on your PC by the Smart writer itself, and takes about a second a photo
with a graphics card.

### About the Smart writer

The Smart writer is [Qwen3-VL 4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF), an
open-source model (Apache 2.0 licence) that both writes and looks at pictures, run on your PC by
[llama.cpp](https://github.com/ggml-org/llama.cpp) (MIT licence).

- **Private:** your text never leaves your computer. No account and no key.
- **One download:** 3 GB (the writer and its picture reader), saved in
  `%LOCALAPPDATA%\AIVideoStudio\models`. A cancelled download carries on from where it stopped.
  **Settings → Smart writer** shows its state and can download or repair it.
- **Memory:** about 5 GB while it writes, given back straight after. If the PC is short of memory,
  too slow, or anything else goes wrong, the app uses Quick split and tells you why.
- **Graphics card:** turn on **Settings → Use the graphics card** to run it on an NVIDIA, AMD or Intel
  card instead of the processor. On an RTX 4060 a script takes about 3 seconds instead of about 20. A
  new install turns it on when the PC has graphics it can use (Intel and AMD graphics built into the
  processor count); an update keeps your choice. It needs about 3 GB of video memory and goes back to
  the processor by itself if the card can't be used.
- **It can be wrong.** It is a small model. Read the script before you render: it sometimes changes a
  detail, such as "every workday" becoming "every day".

<details>
<summary>Stock clips checked before the video</summary>

With the Smart writer downloaded, **Settings → Smart writer → Check stock clips** looks at every stock
clip a video will show, before anything is made:

- The writer reads what Pexels or Pixabay says the clip shows; a clear "no" (roast pork for "roast
  thermometer") is skipped at once.
- The photo model looks at the clip's preview picture, and the writer judges what it saw. A clip that
  shows something else is swapped for the next one, so you never see clips switching.
- After 4 clips with no fit the scene becomes an AI picture (at most 1 scene in 10, if AI pictures are
  downloaded). Without AI pictures, a question before the video asks about those scenes: **Use this** or
  **Try the next clip**.
- A long line that shows two clips gets both checked. Clips you picked in the Storyboard are left alone.

It adds time before the video starts: on an RTX 4060 about 40 seconds for a 60 second video and about 3
minutes for a 3 minute one. On the processor it is about 4 times slower, so it is on by default only
when the Smart writer uses the graphics card. The models are small and still miss some clips.

</details>

### Facts from Wikipedia

When you type an idea that asks for facts ("top 5...", "fastest...", "latest..."), the Smart writer
first reads the best matching Wikipedia pages and is told to use only what they say; the page names
the pages. Only the search words leave your PC. It is much better than the model's own guesses, but
not perfect (rankings and "newest" models can still come out wrong), so read a fact video before
posting it. **Settings → Look facts up on Wikipedia** turns it off.

### Other languages

**Make it in another language** (on a project card, and on the page that opens when a video is
finished) makes a copy in **Spanish, French, Italian, Portuguese (Brazil)** or **Hindi**. The Smart
writer translates the lines; the pictures, clips and cards stay; the voice and captions change to that
language. The copy opens in the Storyboard first, because the Smart writer is a small AI: its
translations are understandable but have mistakes, so read the lines (or have someone who speaks the
language read them) before making the video. Each language has its own voices (Spanish, Italian,
Portuguese and Hindi a female and a male one, French a female one).

## Storyboard

The Storyboard is the same video as the script, shown scene by scene. Everything you change there is written
into the script, and the other way round.

![Storyboard](docs/storyboard.png)

| On each scene | What you can do |
|---|---|
| The line, what it shows, the card | Click the scene and edit them in place. The picture follows. A card is optional (`Win + V`). |
| The **...** menu (or right-click) | **Another clip**, **Make the picture again**, **Use an AI picture instead**, **Use a stock clip instead**, **Hear it**, **Move up**, **Move down**, **Add a scene after it**, **Automatic length**, **Delete scene**. |
| The strip of pictures above | Click one to jump to its scene. Drag its edge to make that scene longer or shorter (half-second steps, 1 to 30 s); double-click it to go back to automatic. |

**Undo** and **Redo** (or Ctrl+Z and Ctrl+Y) step through up to 50 changes, including a "Change it"
rewrite. **Video settings** holds the shape, voice, captions, music and style of this video,
**Thumbnail** the thumbnail editor, and **Log** what happened while it was made.

### Tell it what to change

At the bottom of the Storyboard, and on the page of a finished video, there is a box:
**Say what to change**. Type it in your own words and press **Change it**:

- "make it shorter", "make the start more exciting", "sound more serious", "write it for kids"
- "remove the part about pinning", "put the last scene first"
- "the third picture should be a cat on a laptop", "add a line telling people to subscribe"

The Smart writer rewrites the script, the Storyboard marks the scenes that **changed**, and nothing is
rendered until you press **Make video**. Scenes that did not change keep their clips and pictures. It
changes the script only: not the voice, the captions or the music. It is a small AI model: if it
changes nothing, or the wrong thing, say it another way or edit the card yourself. Ctrl+Z on the Script
editor brings the old lines back.

### Long videos (3, 5 and 10 minutes)

Pick **3 min**, **5 min** or **10 min** in **How long?** (Classic video) or **Length** (Storyboard). The
Smart writer plans the video as parts, then writes one part at a time: 3 to 10 parts of about 13 scenes,
each with a title. **Cancel** keeps the parts already written. A 10 minute script took about 70 seconds
on a desktop with an RTX 4060.

Each part starts with a `Chapter:` line in the script. In the Storyboard each chapter is a heading that
folds open and shut; in the video its title is shown as a card on its first scene; with three or more
chapters, their times (`0:00 Where coffee grows`) are added under the description, which YouTube turns
into chapters, and saved as `name.chapters.txt`.

A long video is made in parts of 20 scenes that are joined at the end, with the sound mixed once for the
whole video, so the music never restarts. A 3 minute video peaked at about 2 GB of memory and took about
8 minutes; a 10 minute one peaked at 3 GB and took about 22 minutes (1080p, with captions and music).

## My videos

Every video you make is saved as a project: its script, its settings (shape, voice, captions, look,
length, music) and its AI pictures. The **My videos** page shows them as cards, newest first, with a
search box for titles and scripts. A Storyboard you leave without making the video is kept as a
**Draft** card.

![My videos](docs/projects.png)

| On each card | What it does |
|---|---|
| **Open** | Puts the video back in the Storyboard with its settings and AI pictures, ready to change and make again. |
| **Change it** | Opens it and takes you to the **Say what to change** box. |
| **Play**, **Show in folder** | The video file. |
| **Make a copy** | The same video in the other shape (9:16 or 16:9) or with another voice. Same shape: the AI pictures are reused. Another shape: new pictures are made. |
| **Rename** | Type a new name and press Enter. |
| **Delete** | Removes the project and its saved pictures. Your video file is kept. |

**Both shapes at once:** **Make both shapes** on the Storyboard makes the video in its shape, then in
the other (saved as `name.mp4` and `name (16x9).mp4`, kept in the same project). AI pictures are made
again for the second shape. **Two versions:** set **Versions** to `2` to render the script twice with
different clips in every stock scene (`name.mp4` and `name (version 2).mp4`); the voice is made once, so
it takes well under twice as long.

### Thumbnail, title, description and tags

After every render the app saves `name.thumbnail.jpg` beside the video: the sharpest frame from a pause
between lines, with the title across it, in the video's shape. The finished video's page shows a title, a short
description and tags for posting, written by the Smart writer, each with a **Copy** button, also saved
as `name.upload.txt`. Nothing is uploaded or posted anywhere.

The Storyboard's **Thumbnail** tab is the thumbnail editor. It starts from the automatic thumbnail and
works in layers: **Background** (any scene's picture or one from your PC, with blur, darken, brightness
and contrast), **Text** (font, size, colour, outline, shadow, glow, a band, tilt), **Draw** (brush,
arrow, circle, box), **Stickers** (30 emoji and arrows) and **Photos** (search Pexels and Pixabay, or
add your own; a stock photo's credit goes into the credits file). Drag a layer to move it, drag its
corners to resize and the round handle to turn it; arrow keys nudge, Delete removes, Ctrl+Z and Ctrl+Y
undo and redo. **Reset to automatic** goes back to the one the app makes.

The **Thumbnails** page lists every video's thumbnail, marked **Edited** or **Automatic**. **Edit**
opens the editor there; **Start over** begins from a plain background; **Save as picture** puts a copy
wherever you want. Saving an edit of a made video replaces its `.thumbnail.jpg`, so it is ready to
upload. **+ New 16:9 thumbnail** and **+ New 9:16 thumbnail** make free thumbnails that belong to no
video.

![The Thumbnails page](docs/thumbnails.png)

## Pictures, voice and sound

### AI pictures (optional)

Stock sites have no clip of a clipboard history window or a robot holding your product. The **AI
pictures** tab in Settings can download an open-source image model
([Z-Image Turbo](https://huggingface.co/Tongyi-MAI/Z-Image-Turbo)) that draws those pictures on your
own PC. Nothing is sent anywhere, and nothing is installed unless you press **Download** there. The
download is about 4.2 GB, once; it also uses the Smart writer's file.

| Your PC | What to expect |
|---|---|
| A graphics card with about 8 GB of video memory | Best. A picture takes around 20 seconds on an RTX 4060. |
| No graphics card, or one that can't make the picture | A smaller picture on the processor, which can take several minutes; the app remembers that for next time. |

Integrated graphics haven't been tested yet. A picture needs about 5 GB of free memory at full size, and
the app makes a smaller one with less.

Ask for a picture in any script with `ai:` and a description:

```
Visual: ai: a laptop screen showing a list of copied text, a hand on the keyboard
Voice: Press the Windows key and V to open your clipboard history.
```

The picture is made while the video is made and gets the same slow zoom as a photo. **New from text**
writes the descriptions for you: under **Use AI pictures for** choose the scenes stock footage can't
show (the default), every scene, or only your own `ai:` lines; **Look** sets one style for the whole
video. If a picture can't be made, that scene uses stock footage instead and the Log says why. You are
responsible for what you ask it to draw and how you use the pictures.

<details>
<summary>Speed settings for AI pictures</summary>

The **Speed** row in the AI pictures tab chooses the picture size: **Fast** (384 x 672), **Balanced**
(480 x 848) or **Best** (576 x 1024). Smaller pictures are made much faster and enlarged to the video's
size once, carefully, before the slow zoom. On a PC without a graphics card the app starts on Fast,
never goes above it on the processor, gives only the first two scenes an AI picture by default, and
before a long render says how long it will take and offers to make two pictures and use them again.
**Test speed** times a tiny picture a few ways on the processor and keeps the fastest; **Copy results**
puts the numbers on the clipboard. **Settings → AI picture threads** sets the thread count by hand.
**Make pictures on** chooses where pictures are made: **Auto** (the graphics card, and the processor if
the card fails), **Graphics card** only (a scene whose picture fails uses a stock clip), or
**Processor** only.

</details>

### Image editor

The **Image editor** page has three tools, and one habit for all of them: **paint first, then act.**
Open a photo, paint over a part of it with the brush (**Paint**, **Rub out**, **Brush size**,
**Clear**), and pick a tool:

- **Change:** type what the painted part should become and press **Change it**. Only that part changes.
  Name the thing: "make the car green" works, "make it green" may not. **Select all** paints the whole
  photo ("make it look old"). **How much** (Little, Some, A lot) sets how far it may go.
- **Erase:** paint over something and its shadow, and press **Erase**. It's gone in a few seconds. With
  AI pictures downloaded, a second version follows about 20 seconds later, touched up to look like a
  real photo; both stay in the row. Very big things (a third of the photo or more) can leave a smudge.
- **Remove background:** press **Remove** and the background goes. Fix it with the brush: **Paint**
  brings a part back, **Rub out** removes more. **Save as picture** keeps it see-through as a PNG; in a
  video or as a thumbnail layer it goes on white.

Every try stays in the row underneath, and **Try again** makes another version. **Save as picture**
saves it (Pictures folder by default), and **Use in a new video** opens Classic video with it added as
a photo. The same editor opens from **Change it...** on a photo there and from **Change with
words...** on a thumbnail's background or picture.

**What it needs:** Erase and Remove background work without a graphics card (about 3 and 7 seconds a
photo on the processor). Their models (106 MB and 91 MB) are downloaded once: by the installer if
**Download the AI photo tools now** is ticked (it is by default), otherwise the editor asks the first
time. After that they work offline. Change, and Erase's touched-up version, use the AI pictures model:
about 20 seconds with a graphics card, a few minutes without. Erase uses
[LaMa](https://github.com/advimman/lama) and Remove background
[BiRefNet](https://github.com/ZhengPeng7/BiRefNet), both open source; see `THIRD-PARTY-LICENSES.md`.

### Drawn styles: Blackboard and Drawing

**Style** (under Options in Classic video, and in the Storyboard's **Video settings**):
**Blackboard** turns every scene into white chalk lines on a dark board, like a teacher explaining;
**Drawing** turns it into a simple drawing with flat colours and dark outlines. Each scene draws itself
on screen in its first two seconds, then stays. The **Explainer** template uses Blackboard.

It is made from the picture each scene already has (a stock clip's middle frame, an AI picture or your
own image) with simple image maths, not AI, so it is quick on any PC: about 2 seconds a scene, and the
whole render is no slower than a normal one. Busy stock clips make busy drawings; simple pictures make
the best ones.

### Voices

Pick a voice on the **Storyboard**, set its **Speed** (Slower, Normal, Faster; Slower suits long
videos), and press **Preview Voice** to hear it before rendering. All voices are free, with no account
or key. They are spoken on your PC by [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M), an
open-source speech model (a one-time 0.35 GB download), so they work with no internet.

| Group | Voices | Delivery |
|---|---|---|
| Viral / Shorts | Max, Cole, Zoe, Mia (US) | fast and punchy, very short pauses |
| Tech / Short-Form Hype | Guy, Jenny, Steffan (US) | a bit faster and brighter, short pauses |
| Deep / Storyteller | Christopher, Eric, Roger (US) | a bit slower and lower, longer pauses |
| Professional / Tutorial | Aria, Andrew, Ava (US) | clear, even pace |
| Accents & Regional | Ryan, Sonia, William (UK) | natural pace |
| Classic (low quality) | the four voices from earlier versions | read exactly as before, no studio processing |

The first four groups get **studio processing**: natural breath pauses at commas and full stops, then
broadcast mastering (low-end warmth, compression so every word is audible, loudness set to −14 LUFS,
the level YouTube Shorts, Reels and TikTok play at). Up to version 3.7 the app used Microsoft Edge's
online voices; that service stopped answering in October 2026. They are still under **Settings → Voice
→ Use Microsoft's online voices**, in case it comes back.

### Captions

Captions are on by default: the words appear on screen as they are spoken, timed from the voice itself,
so they stay in sync without any setup. Change how they look, or turn them off, in the **Captions** row
on the Storyboard. Scenes without a `Voice:` line have no captions. The `.srt` file saved next to the
video can be uploaded to YouTube as real subtitles (**Subtitles → Upload file → With timing**).

### Background music

The app comes with eight public-domain tracks (CC0: free to use in any video, including monetised ones,
no credit needed). With the track set to **Auto (fits the video)**, the app picks one by what the video
is about: calm for tech and money, upbeat for motivation and kids, dramatic for stories. Music is on by
default for new installs. It plays at about 25% volume in the pauses and dips to about 9% whenever the
voice is speaking. Drop your own tracks into `Documents\AI Video Studio\Music` (**Open folder**), or
**Browse** for any audio file.

**Cuts on the beat and smart framing** (Settings, on by default): with music on, each change of scene
moves to the nearest beat (at most a quarter of a second, and never before the line has been said). When
a wide clip is cut down for a Short, or the slow zoom moves in, the frame heads toward the part of the
picture with the most detail instead of always the middle. **Sound effects** (on by default): a short
pop when a card appears, made by the app itself, so there is nothing to download. **Start and end
cards** (off until you turn them on): a 2-second card with your channel name before every video and one
after it (default "Subscribe for more").

<details>
<summary>Moving pictures (beta, graphics card only)</summary>

In the **AI pictures** tab in Settings, **Make AI pictures move** downloads Wan 2.2 TI2V 5B (8.5 GB,
Apache 2.0), and **Which pictures move** turns an AI picture into a short moving clip instead of a still
with a slow zoom: the first AI scene of each video, or every AI scene. The picture is the clip's first
frame, so the scene still shows what you saw in the Storyboard; the clip plays forward and then
backward, so it fills a longer scene without a jump.

Measured on an RTX 4060 (8 GB): about 1.5 minutes per clip, 6.9 GB of graphics memory. It needs a
graphics card: on the processor it stays off, and the scene keeps its still picture. If a clip can't be
made, the still picture is used and the video is made anyway.

</details>

<details>
<summary>My voice (beta, NVIDIA graphics card only)</summary>

**Settings → My voice → Make my voice**: read six sentences out loud, and the app speaks your scripts in
a voice like yours, made with KittenTTS 2 from about 27 seconds of your recording. The first time it
installs the **voice pack** (about 7 GB, about 15 minutes here: PyTorch for your graphics card and the
voice model), which can be stopped and carried on later, and removed again on the same page. Then it
plays a test line, and **My voice (beta)** appears in the voice list.

Measured on an RTX 4060 (8 GB): about 26 s to load once per video, then about as long as the speech
itself (20.8 s of speech in 20.7 s), 4.9 GB of graphics memory. It needs an NVIDIA card with 6 GB or
more: on the processor it is about 10 times slower than the video, so on other PCs the button explains
why it isn't available. In a test it sounded "about 70 percent" like the person; a quiet room and your
normal reading speed help most. Captions follow the words closely but not exactly, because the timings
are estimated. If a line can't be made, that line uses the normal voice. Your recording stays on your PC.

</details>

## Writing a script

Every line starts with `Visual:` or `Voice:`, in pairs. `Visual:` is the stock footage search; `Voice:`
is what gets spoken over it. One pair is one scene.

```
Visual: frustrated person typing laptop
Voice: Did you know you are copying and pasting completely wrong on Windows?

Visual: hands on glowing keyboard
Voice: Press the Windows key and the letter V to unlock your clipboard history.
```

See [example_script.txt](example_script.txt) for a full worked example. Paste a script into the **Script
editor** (Settings → Advanced) and press **Make video**.

<details>
<summary>Optional per-scene lines: Duration, Padding, Zoom, Card, Chapter</summary>

Any scene can add these lines after its `Visual:`, in any order. Scripts without them work as before.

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
| `Duration:` | `auto`, or seconds like `4.5s`. A set duration is exact: a longer voice line is cut short, with a warning in the log. | `auto`: the scene lasts as long as its voice line, plus padding |
| `Padding:` | seconds like `0.5s` of pause after the voice line (ignored when `Duration:` is set) | the **Scene padding** setting |
| `Zoom:` | `in`, `out`, or `none`: a slow 1.0× → 1.1× Ken Burns zoom | a subtle zoom, stronger on photos and still footage |
| `Card:` | text drawn over the footage (see below) | no card |
| `Chapter:` | a chapter title, on a chapter's first scene | no chapter |

A scene with no `Voice:` line is a silent shot and needs a `Duration:`, for example a logo held for
`Duration: 2s`. When a voice line runs longer than 6 seconds and has no set duration, the scene cuts
between **two different clips** halfway through. Scenes join with a short 0.3 s crossfade.

**Cards.** Stock footage cannot show a keyboard shortcut or a figure, so a scene can put it on screen
with a `Card:` line. What you write picks the look:

<img src="docs/card.png" alt="A Win + V card over stock footage" width="240" align="right">

| You write | You get |
|---|---|
| `Card: Win + V` (parts joined by `+`) | keycaps, one per part |
| `Card: $120,000` or `Card: $120,000 \| after 30 years` | a big line, with a small one under it |
| `Card: Paste; Pick a length; Done` (parts split by `;`) | a list, the items appearing one by one |

Anything else is shown as a big title. The card pops in as its scene starts and fades out as it ends,
in the half of the frame the captions are not using, in your caption colour. **New from text** adds
cards by itself when a line says to press keys or is about a dollar amount, a percentage or a large
number (at most half the scenes); they arrive as `Card:` lines you can edit or delete. **Settings → Add
cards automatically** turns this off.

</details>

<details>
<summary>Your own footage and images: <code>local:</code></summary>

Start a `Visual:` with `local:` to use a file instead of stock footage: a screen recording, your own
b-roll, a screenshot or a photo.

```
Visual: local:C:/Users/me/Videos/demo.mp4
Visual: local:screenshots/settings.png
```

Videos: `.mp4 .mov .mkv .webm .avi .m4v` (their own sound is dropped). Images: `.png .jpg .jpeg .webp
.bmp`. A relative path is looked up in the folder the video is being saved to. Every `local:` file is
checked before anything is downloaded, so a typo fails straight away.

</details>

<details>
<summary>Write scripts with ChatGPT, Claude or Gemini</summary>

Copy this prompt into the AI of your choice, replace the topic, and paste its exact output into the
Script editor:

> You are an expert short-form video scriptwriter for TikTok and YouTube Shorts.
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
> Voice: Here is a simple setting tweak to fix it in seconds.

</details>

## Slow PCs

- **Memory:** 16 GB is recommended. The Smart writer needs about 5 GB while it writes; if the PC is short
  of memory or anything goes wrong, the app uses Quick split and says why.
- **No graphics card is fine.** It only speeds up AI pictures, Moving pictures and My voice. On the
  processor, AI pictures start on Fast and are made smaller; tick **Fewer pictures, a little slower
  voice** for picture stories; and the drawn styles ([Blackboard and Drawing](#drawn-styles-blackboard-and-drawing))
  are quick on any PC.
- **3D videos:** set **Settings → 3D drawing → Built-in graphics light** to save battery and time. Auto
  already picks a lighter look on built-in graphics.
- **Check stock clips** adds time before the video starts and is on by default only when the Smart
  writer uses the graphics card.
- **Pick a shorter video:** length is the biggest part of render time.

## Options

Shape, voice, length, captions and the AI picture look are set per video on the **Storyboard**; the rest
are in **Settings**.

| Setting | Choices |
|---|---|
| Aspect ratio | `9:16` for Shorts / TikTok / Reels, `16:9` for YouTube |
| Resolution | `1080p` (8000k bitrate) or `720p` (5000k) |
| Scene padding | `0s`, `0.25s` (default), `0.5s` or `1s` of pause after each voice line |
| Voice | 20 free neural voices that run on your PC (see [Voices](#voices)) |
| Length | `Auto` (default), or fit to `15 s`, `30 s`, `60 s`, `3 min`, `5 min` or `10 min`. The app adjusts pauses first, then speeds the voice up or down by at most 15% (keeping its pitch). A far-too-long or too-short script is rendered as close as it gets, and the Log says roughly how many words to cut or add. Scenes with their own `Duration:` or `Padding:` are left as written. |
| Versions | `1` (default) or `2`: the same video twice, with different clips |
| Saving | **Ask where to save each video** (default), or save to the default path with numbered names so none is overwritten |
| Captions | On or off. Style: `Highlight`, `One word` or `Plain`. Size: `Small`, `Medium`, `Large`. Highlight: yellow, green, cyan, pink, white or black. Position: `Lower`, `Center` or `Top` |
| Background music | On or off, with any track; ducks under the voice automatically |
| Theme | Dark (default) or light. A see-through window on Windows 11 is off by default |
| Start and end cards | Off (default) or on: a 2-second card with your channel name before every video, and one after it (default "Subscribe for more"). They are added when the video is made, not written into your script |

Output size follows both settings: 9:16 at 1080p is 1080×1920, 16:9 at 720p is 1280×720, and so on.
**Stop a render** with **Cancel**: it stops within a second or two and leaves no unfinished file behind.

## Where things go

| | |
|---|---|
| Settings | `%APPDATA%\AIVideoStudio\settings.json` |
| API keys | Windows Credential Manager, under `AIVideoStudio/...` |
| AI models | `%LOCALAPPDATA%\AIVideoStudio\models` |
| 3D textures and photo places | `%LOCALAPPDATA%\AIVideoStudio\textures` and `places` (only the ones you used, up to a limit) |
| My videos | `%APPDATA%\AIVideoStudio\projects`: script, settings, thumbnail and AI pictures of each video (about 1 MB a picture). The videos stay where you saved them |
| Free thumbnails | `%APPDATA%\AIVideoStudio\thumbnails` |
| Rendered video | Wherever you choose when the app asks. An existing video is only replaced if you confirm it |
| Next to each video | `<name>.credits.txt` (Pexels/Pixabay creators and pages, handy for a YouTube description), `<name>.srt` (when captions are on), `<name>.thumbnail.jpg`, `<name>.upload.txt` |
| Your music | `Documents\AI Video Studio\Music` |
| Log file | `%APPDATA%\AIVideoStudio\logs\app.log`. It stays on your PC |
| Search cache | `%APPDATA%\AIVideoStudio\cache`, kept for 24 hours (Pixabay's terms require it) |
| Temporary clips | `%TEMP%\AIVideoStudio`, deleted after each render |

### Credits and your videos

Some parts of a video are someone else's work: stock clips, and photos or 3D models whose licence asks
for credit. The app lists them in `<name>.credits.txt` next to the video and shows them when the video is
done, with a **Copy credits** button; paste them into the video's description when you upload it. You are
responsible for the videos you publish and for giving these credits. The app is provided as is, without
warranty (see the [Licence](#licence)).

## If something goes wrong

**The video can't be saved.** If the folder you chose refuses the file, the app does not lose the
render: it saves to your Videos folder, then Desktop, then Downloads, then a temp folder, and the Log
says which. The usual cause on school and work PCs is Windows **Controlled folder access** (ransomware
protection), which blocks unknown programs from writing to Videos, Documents and Desktop. Saving to
Downloads or another folder works, or an administrator can allow the app under **Windows Security →
Virus & threat protection → Ransomware protection**.

**Report a problem.** When a render fails, the error card has a **Report this** button, and
**Settings → Help & about → Report a problem** works at any time. Both open a report you can read and
edit before anything happens: the app version, your Windows version, a few settings, the error, and the
last lines of the log. API keys, your Windows user name and the spoken lines of your script are removed
first. Nothing is sent by the app: **Open GitHub issue** opens a prefilled issue in your browser for you
to submit, and **Copy to clipboard** lets you paste the report anywhere else.

## Privacy

AI Video Studio does not collect or send personal data, and it has no account. It connects to other
systems only to do what you ask of it:

| When | Where | What leaves your PC |
|---|---|---|
| Stock footage and thumbnail photos | Pexels and Pixabay | Your search words, with your own API key |
| 3D what-if videos, Explain a topic and "top 5 / latest" ideas | Wikipedia and Wiktionary | Only the search words |
| 3D textures and photo places | This project's own GitHub releases (nearly all from Poly Haven, CC0) | Nothing about you; a download of the ones a video needs |
| Texture previews in **Change textures...** | Poly Haven | A request for each preview picture, naming the app (`AIVideoStudio`) |
| First use of a feature: the Smart writer, AI pictures, Moving pictures, Image editor tools, voice, fact checker | Hugging Face and this project's GitHub releases | Nothing about you; these are one-time file downloads |
| My voice's first setup | The package servers for Python and PyTorch (`pythonhosted.org`, `pytorch.org`) and the voice model | Nothing about you; a one-time download |
| A promo from a GitHub link | GitHub | The link, to read that project's README and pictures |
| Updates | GitHub | A request for this project's latest version number, with nothing about you; turn it off under **Settings → Updates** |
| Only if you turn on **Use Microsoft's online voices** | Microsoft Edge's online text-to-speech | Your script text |

With the same Updates switch on, the first start of a new install or update downloads one tiny file
from this version's GitHub release (`app-data-1.bin` for an install, `app-data-2.bin` for an update),
once. GitHub counts downloads, so this counts installs; nothing else is sent. An update is only
downloaded when you press **Update now**; it comes from this project's GitHub releases and is checked
against the SHA-256 published with the release before it is run.

The Smart writer runs entirely on your computer: text you paste into **New from text** is not sent
anywhere. The voiceover is made on your PC. Settings and API keys stay on your computer. The app keeps a
log file on your PC to help with problems; it is never sent by the app, and a problem report quotes from
it only when you choose to send one, after you have seen the text.

## How it works

<details>
<summary>The technical side: what runs where, and how a video is made</summary>

Everything below runs on your PC. The window is written in Rust with [Slint](https://slint.dev), the engine
behind it in Python; the heavy AI parts are separate open-source programs and models that the app starts and stops itself.

### What runs where

| Job | Made by | How it runs |
|---|---|---|
| Script writing, rewriting, translating, looking at photos | [Qwen3-VL 4B](https://huggingface.co/Qwen/Qwen3-VL-4B-Instruct-GGUF) | [llama.cpp](https://github.com/ggml-org/llama.cpp)'s `llama-server`, started on `127.0.0.1` (your own PC) and stopped when it is not needed. Two small trained add-ons (picture stories, 3D what-ifs) are switched on per request. |
| Voices | [Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) | `onnxruntime`, with the bundled `espeak-ng` turning words into sounds |
| AI pictures | Z-Image Turbo | `stable-diffusion.cpp`, started once per picture as its own process, and stopped the moment you press Cancel |
| Moving pictures, My voice | Wan 2.2, KittenTTS 2 | Graphics card only |
| Image editor | LaMa (erase), BiRefNet (remove background) | `onnxruntime` on the processor |
| 3D fact checker | LettuceDetect | `onnxruntime` on the processor |
| Video and sound | FFmpeg (bundled) and MoviePy | Pictures are composed frame by frame, then encoded |

### How a normal video is made

```mermaid
flowchart LR
    A[Script] --> B[Voices]
    B --> C[Footage]
    C --> D[Timeline]
    D --> E[Pictures + captions]
    E --> F[Soundtrack]
    F --> G[MP4 + extras]
```

The render runs on a background thread and never touches the window; it reports progress through a
queue the window reads. The order is chosen so mistakes show up before anything is downloaded:

1. **Read the script** and check that every `local:` file exists.
2. **Voices first:** each voice line decides how long its scene lasts.
3. **Footage:** for each scene, search, download and note the credit.
4. **Timeline:** where every shot sits, with crossfades centred on the cuts.
5. **Pictures:** each shot is framed, zoomed, faded and composited, with captions on top.
6. **Soundtrack:** voices placed at their scene starts, music ducked beneath them.
7. **Encode** to a temporary file, then move it to where you chose. A cancelled render leaves nothing behind.

### Voices, captions and sound

- The voice engine returns the audio and when each word is spoken. Studio voices then get **breath
  pauses** (short at commas, longer at full stops, added after the line is made so its intonation stays
  natural) and **mastering**: a 70 Hz high-pass, a little low warmth at 150 Hz, 3:1 compression, loudness
  set to −14 LUFS in two passes, and a limiter at −1.5 dB.
- **Captions** come from the same word timings: words are grouped into a few at a time, and one clip
  looks up which word is lit at each moment, so a 200-word video costs little.
- **Music** is ducked under the voice, and scene changes move to the nearest beat.

### How stock clips are chosen and checked

- **Search order, most specific first:** for each version of the search words (as written, then their
  core words): Pexels in the video's orientation, Pexels in any orientation, then Pixabay if you set a
  key. Searches are cached for 24 hours (Pixabay's terms require it), and every clip keeps its credit.
- **Checking (optional):** the Smart writer reads what the site says the clip shows, and a clear "no"
  drops it. For the clips left, the photo model describes the preview picture and the Smart writer
  judges it. A site's tags are not trusted alone ("covid-19, coronavirus, crash" would pass for "stock
  market crash"). After several clips with no fit, the scene becomes an AI picture, or you are asked.

### How a 3D what-if video is made

```mermaid
flowchart LR
    A[What-if] --> B[Wikipedia pages]
    B --> C[12 facts]
    C --> D[Steps from the add-on]
    D --> E[Fact check]
    E --> F[Scenes + timeline]
    F --> G[3D drawn in a browser]
    G --> H[MP4]
```

1. **Pages:** the Smart writer names up to four Wikipedia pages; if fewer than four are found, a search
   fills the gap. Only the search words leave your PC.
2. **Facts:** 12 sentences are picked from the pages, preferring ones that share the idea's words.
3. **Steps:** the what-if add-on writes 3 to 6 steps as JSON, each listing the numbers of the facts it
   rests on, at temperature 0 so the same facts give the same steps. If the facts cover nothing, it
   says so.
4. **Fact check:** LettuceDetect marks words in a step that the facts don't back. It only warns: a
   doubtful step stays in the story, marked yellow.
5. **Scenes:** a photo place or a built one is chosen from the words, steps become moments (walk, point, shake, jolt), the
   camera and sounds are planned, and each scene's length comes from its voice line.
6. **3D:** the scene is drawn by three.js in a headless browser (Edge, Chrome, Brave, Chromium or
   Vivaldi, or Windows' own WebView2). For every frame the app asks the page to jump to time *t*, takes
   a picture, and sends it to FFmpeg. With the graphics card the full look is used; on built-in graphics
   the light look.
7. **Textures:** downloaded the first time a video needs them and kept (at most 200 MB). Without them
   the places use materials drawn by code, so a video is always made.

Promo videos are drawn the same way, by a browser frame by frame.

</details>

## Run from source

Needs **Python 3.10+** and **Rust** ([rustup.rs](https://rustup.rs), with Microsoft's C++ Build Tools) for
the window. FFmpeg comes from `imageio-ffmpeg`, so you do not need to install it separately.

```bash
git clone https://github.com/bodrumundenizi-beep/free-ai-video-generator.git
cd free-ai-video-generator
pip install -r requirements.txt
cd shell
cargo run --release
```

The window is written in Rust with Slint (`shell/src`, `shell/ui`); it starts `shell/engine.py`, which
does the work.

The Smart writer also needs llama.cpp, the program that runs its model. This fetches the pinned,
checksum-verified Windows build into `vendor/llama/`:

```bash
python packaging/fetch_llama.py
```

Without it the app still runs and uses Quick split.

<details>
<summary>Build the installer yourself</summary>

```bash
pip install -r requirements.txt -r requirements-build.txt
python -m pytest
python packaging/make_icon.py
python packaging/fetch_llama.py
python packaging/fetch_espeak.py
python packaging/fetch_birefnet.py
python packaging/fetch_lama.py
(cd shell && cargo build --release)
pyinstaller --noconfirm --clean packaging/ai_video_studio.spec
"%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe" /DMyAppVersion=5.8.0 packaging\installer.iss
```

Inno Setup goes to that folder when installed for one user; installed for everyone, it is
`C:\Program Files (x86)\Inno Setup 6\ISCC.exe`.

To time renders on your own PC: `python -m vidgen.bench --runs 3` from `src`, or
`AIVideoStudioEngine.exe --bench` in the installed app (the report lands on the Desktop).

Releases are built automatically by GitHub Actions when a `v*` tag is pushed.

</details>

## Code signing policy

The Windows builds are **not code-signed**, so Windows shows a SmartScreen warning the first time you
run them (see [Download](#download)). The project has applied to the
[SignPath Foundation](https://signpath.org/) for free open-source code signing, which wants a more
widely known project first; it will apply again later.

- **Builds:** every release is built from this repository by GitHub Actions
  ([release workflow](.github/workflows/release.yml)); nothing is built or uploaded by hand.
- **Committers, reviewers and approvers:** the repository owner,
  [@bodrumundenizi-beep](https://github.com/bodrumundenizi-beep).

## Licence

MIT: see [LICENSE](LICENSE).

The released builds redistribute several third-party components under their own licences, including an
LGPL library and a GPL FFmpeg binary. See [THIRD-PARTY-LICENSES.md](THIRD-PARTY-LICENSES.md).
