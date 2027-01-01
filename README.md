# Dawwer · دوّر

[Windows x64 · Dawwer.exe](https://github.com/mohammadabulebda00/dawwer/releases/latest/download/Dawwer.exe) · [Release notes](https://github.com/mohammadabulebda00/dawwer/releases/latest) · [SHA-256](https://github.com/mohammadabulebda00/dawwer/releases/latest/download/SHA256SUMS.txt)

[Microsoft Store](https://apps.microsoft.com/detail/9PH5C376WBXB) (in review: the page opens once Microsoft approves the app)

**Find any file by the words inside it.** Type a word you remember from a contract, a bill, a certificate or a report, and Dawwer shows every file that contains it, with the sentence and the page. It works offline, in Arabic and English, and it reads scanned papers and photos too.

**Now your AI agent can use it too.** Dawwer is an [MCP server](#use-it-from-your-ai-agent-mcp): Claude Code, Codex, Cursor or Claude Desktop can search your PDFs, Word, Excel and PowerPoint files, and read scanned pages, without uploading anything.

![An AI agent uses Dawwer to find a scanned lease by the words "parking space", reads page 2 by OCR, and answers that the notice period is 60 days](docs/dawwer-mcp.gif)

[![Tests](https://github.com/mohammadabulebda00/dawwer/actions/workflows/tests.yml/badge.svg)](https://github.com/mohammadabulebda00/dawwer/actions/workflows/tests.yml)
[![Download](https://img.shields.io/github/v/release/mohammadabulebda00/dawwer?label=Download%20for%20Windows)](https://github.com/mohammadabulebda00/dawwer/releases/latest)

![Dawwer finding the word "March" in a photographed electricity bill and in a slide](docs/screenshot-en.webp)

## What makes it different

- **You don't need the file name.** You remember what the file says, not what you called it. Dawwer finds `scan_0042.pdf` when you type "rent", because the word is inside.
- **It reads scans and photos.** A photographed bill or a scanned contract has no text at all, only pixels. Dawwer reads the words in them, in Arabic and English.
- **It understands Arabic spelling.** It finds the word however it was typed: with or without hamza, ة or ه, with diacritics or with «ال» in front.
- **It shows where.** Each result shows the sentence with your words highlighted, and the page, sheet or slide it is on.
- **It stays on your computer.** No account, no upload, no internet.

## Search tricks

| Type | You get |
| --- | --- |
| `rent contract` | files with both words, in any order |
| `"notice period"` | the exact phrase |
| `invoice -paid` | invoices, without the files that say "paid" anywhere |

**Newest first** sorts by date. Each result also lists the other pages that match.

In the window: drag a folder onto it to add it, `Enter` opens a result, `Ctrl+Enter` shows it in its folder, `Ctrl+Shift+C` copies its path, `Esc` clears, `F5` reads new files now (it also does that by itself every 10 minutes). Right-click a result for the same actions.

## Use it from your AI agent (MCP)

Coding agents read plain text well, but they stall on a scanned contract, a photographed receipt, an Excel sheet or a 300-page PDF. Dawwer gives them four tools:

| Tool | What the agent gets |
| --- | --- |
| `search_files` | every local document that contains the words, with the page, sheet or slide and a snippet |
| `read_file` | the text of a PDF, Word, Excel, PowerPoint, image or scan; one page at a time, or in pieces |
| `index_folders` | adds a folder to the index in the background (read only, later runs only read changed files) |
| `index_status` | which folders are indexed and how far indexing has got |

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). Then:

**Claude Code**

```powershell
claude mcp add dawwer -- uvx --from git+https://github.com/mohammadabulebda00/dawwer dawwer mcp
```

**Codex** (`~/.codex/config.toml`)

```toml
[mcp_servers.dawwer]
command = "uvx"
args = ["--from", "git+https://github.com/mohammadabulebda00/dawwer", "dawwer", "mcp"]
```

**Claude Desktop, Cursor, Windsurf and others** (their MCP JSON file)

```json
{
  "mcpServers": {
    "dawwer": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/mohammadabulebda00/dawwer", "dawwer", "mcp"]
    }
  }
}
```

Then ask things like *"find the lease that mentions the parking space and tell me the notice period"* or *"which of my invoices from March are still unpaid?"*. The first time, the agent asks you which folder to index.

- **What the agent may read:** files in the folders the Dawwer app already indexes, folders you pass with `--folder "D:\Contracts"`, and folders the agent asked to index with `index_folders` (your MCP client asks you first). Anything else is refused.
- **Nothing is changed:** Dawwer only reads your files. The only thing it writes is its own index, in `%LOCALAPPDATA%\Dawwer`, shared with the app.
- **Offline:** search, extraction and OCR all run on your computer.
- **Platforms:** everything works on Windows. On macOS and Linux it reads every format except images and scanned pages, because OCR uses the engine built into Windows.

## Download and use

1. Download **Dawwer.exe** from the [latest release](https://github.com/mohammadabulebda00/dawwer/releases/latest). Nothing to install, no Python needed.
2. Open it, tick the folders you want to search (Documents, Desktop, Downloads, OneDrive), and press **Start**.
3. Type a word. Results appear while you type, and keep improving while Dawwer reads the rest of your files.

The EXE is unsigned. Verify its SHA-256 checksum before opening it. The release page lists a SHA-256 checksum if you want to check the file.

## What it reads

| Files | Where the result points |
| --- | --- |
| PDF, including scanned pages with no text | the page |
| Word (.docx), OpenDocument text | the file |
| Excel (.xlsx, .xls, .xlsb), OpenDocument sheets, CSV | the sheet |
| PowerPoint (.pptx) with speaker notes, OpenDocument slides | the slide |
| Saved emails (.eml) | the file |
| Ebooks (.epub) | the chapter |
| Text, Markdown, HTML, RTF, subtitles, code files | the file |
| Photos and screenshots (JPG, PNG, TIFF, BMP, WebP, GIF) | the file |

Scanned pages and images are read with the OCR that is built into Windows 10 and 11, so it needs no download and nothing leaves your computer. Arabic OCR works when the Arabic language is added in Windows settings.

## Made for Arabic

- `احمد` finds `أحمد`, `شهاده` finds `شهادة`, `الي` finds `إلى`: hamza forms, taa marbuta and alif maqsura are treated as the same letter.
- Diacritics and tatweel are ignored, and Arabic-Indic digits match normal digits (`٢٠٢٦` = `2026`).
- `دفاتر` finds `الدفاتر`, `بالدفاتر` and `للدفاتر`.
- Results show the original text with the matched words highlighted, right to left.

## Private by design

- Everything stays on your computer. Dawwer makes no network connections.
- It only reads files. It never changes, moves or deletes them.
- The index is one file at `%LOCALAPPDATA%\Dawwer\index.db`. **Folders → Delete index** removes it.
- OneDrive files that are only in the cloud are skipped, so Dawwer never downloads them.

## Speed

The first pass reads documents without OCR, so they are searchable within minutes: 351 real course files (books, slides, sheets) took 81 seconds on a normal laptop. A second pass then reads images and scanned pages in the background. Later updates only read new and changed files.

---

## For developers

```powershell
python -m pip install "dawwer[app] @ git+https://github.com/mohammadabulebda00/dawwer"
dawwer                                   # open the window (needs the [app] extra)
dawwer mcp --folder "D:\Documents"       # run as an MCP server over stdio
dawwer index "D:\Documents" --no-ocr     # build or update the index
dawwer search "عقد الإيجار" --json        # search from scripts
dawwer search invoice --kind pdf --kind excel --limit 50 --newest
dawwer status                            # how many files, from which folders
```

`search` exits with 0 when something is found and 1 when nothing is. `--db` points to another index file.

How it works:

- **Index:** SQLite FTS5 with bm25 ranking (file name weighted above body text), WAL mode so search keeps working while indexing.
- **Arabic:** text is normalized before indexing and before searching (`dawwer/text.py`), with a character map so snippets highlight the original words.
- **Extraction:** pypdfium2 for PDF text and page images, the Office Open XML and OpenDocument zip formats read directly, calamine for Excel sheets.
- **OCR:** `Windows.Media.Ocr` through the `winrt` packages. English runs first; the Arabic engine runs when the page isn't clearly English.
- **MCP:** the official Python SDK (`mcp` 2.x), stdio transport; the tools live in `dawwer/mcp_server.py`.
- **Window:** PySide6 (Qt), which shapes and highlights mixed Arabic and English text correctly.

Run the tests:

```powershell
python -m unittest discover -s tests -t . -v
```

Every tagged release is built by [GitHub Actions](.github/workflows/release.yml) from the tagged source, with a SHA-256 checksum.

---

<div dir="rtl">

## بالعربي

**دوّر على أي ملف من الكلام اللي جوّاه.** اكتب كلمة بتتذكرها من عقد أو فاتورة أو شهادة أو تقرير، ودوّر بيطلعلك كل ملف فيه هالكلمة، مع الجملة ورقم الصفحة. بشتغل بدون إنترنت، بالعربي والإنجليزي، وبيقرأ كمان الأوراق الممسوحة والصور.

![دوّر وهو بلاقي كلمة «فاتورة» بملف Word وبجدول Excel](docs/screenshot-ar.webp)

### شو المميز فيه

- **ما بتحتاج تتذكر اسم الملف.** إحنا بنتذكر شو مكتوب بالملف، مش شو سمّيناه. إذا كتبت «إيجار»، دوّر بيلاقي `scan_0042.pdf` لأن الكلمة جوّاه.
- **بيقرأ الأوراق الممسوحة والصور.** صورة الفاتورة أو العقد الممسوح ما فيها نص أصلًا، بس دوّر بيقرأ الكلام اللي فيها، عربي وإنجليزي.
- **بيفهم كتابة العربي.** بيلاقي الكلمة كيف ما انكتبت: بهمزة أو بدونها، بـة أو ـه، مشكّلة، أو قبلها «ال».
- **بيورجيك وين.** كل نتيجة فيها الجملة والكلمة مظللة، ورقم الصفحة أو الورقة أو الشريحة.
- **كل اشي بضل على جهازك.** بدون حساب، وبدون رفع ملفات، وبدون إنترنت.

### التنزيل والاستعمال

1. نزّل **Dawwer.exe** من [آخر إصدار](https://github.com/mohammadabulebda00/dawwer/releases/latest). ما بدّه تثبيت ولا Python.
2. افتحه، اختار المجلدات اللي بدك تدوّر فيها، واكبس **يلا نبلّش**.
3. اكتب كلمة، والنتائج بتطلع وانت بتكتب.

- `احمد` بلاقي `أحمد`، و`شهاده` بلاقي `شهادة`، و`دفاتر` بلاقي `الدفاتر`. التشكيل والتطويل ما بأثروا.
- حط الجملة بين علامتي تنصيص لتلاقيها زي ما هي، وحط `-` قبل الكلمة إذا ما بدك تطلعلك الملفات اللي فيها.
- كل اشي بضل على جهازك. البرنامج بس بيقرأ ملفاتك، وما بغيّر ولا بيحذف اشي.
- لقراءة الصور والأوراق الممسوحة بالعربي، لازم تكون اللغة العربية مضافة بإعدادات ويندوز.

</div>

## Code signing policy

Releases are not signed yet. See the [code signing policy](CODE_SIGNING.md) and the [privacy policy](PRIVACY.md).

## License

MIT

### Indexed preview

Select a search result and press Ctrl+P to preview the first ten indexed sections (up to 3,000
characters each) without opening the document. The app watches the selected root directories for changes and rescans every ten minutes for nested edits.
F5 refreshes immediately. The first refresh after upgrading reindexes old timestamps once.
