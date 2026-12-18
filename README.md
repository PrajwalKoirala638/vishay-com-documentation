# 📚 Vishay.com Documentation Library

### _Every Vishay datasheet, application note, package drawing and white paper — organized, offline, and ready for you._ ⚡

[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Playwright](https://img.shields.io/badge/Playwright-Chromium-2EAD33?logo=playwright&logoColor=white)](https://playwright.dev/python/)
[![SQLite](https://img.shields.io/badge/SQLite-Resumable-003B57?logo=sqlite&logoColor=white)](https://www.sqlite.org/)
[![Made with ❤️](https://img.shields.io/badge/Made%20with-%E2%9D%A4%EF%B8%8F-red)](#-welcome)

---

## 👋 Welcome!

Hello, and thank you for stopping by! 🌟

Whether you are a **student** wiring up your first LED, a **hobbyist** repairing a vintage amplifier, a **professional engineer** designing a power supply, or a **teacher** preparing next week's lab, you have probably met this moment:

> _"I need the datasheet… and the website is slow, the link moved, or I have no internet."_ 😩

This project fixes that. It is a **complete, offline-friendly collection of the documents published in Vishay's online literature library** — together with the **tool that collects them safely and repeatably**. 🚀

Vishay is one of the world's largest manufacturers of **discrete semiconductors and passive electronic components**: diodes, rectifiers, MOSFETs, optoelectronics, power modules, resistors, capacitors, inductors, sensors and more. Their documentation is a gold mine of engineering knowledge — and now you can keep it **right on your own machine**. 💎

---

## 📑 Table of Contents

1. [✨ What Is This Project?](#-what-is-this-project)
2. [🗂️ What You Will Find Inside](#️-what-you-will-find-inside)
3. [🧭 Documentation Types Explained](#-documentation-types-explained)
4. [🏆 20 Benefits of Having These Docs](#-20-benefits-of-having-these-docs)
5. [📖 How to Use These Docs](#-how-to-use-these-docs)
6. [🚀 Quick Start (Desktop)](#-quick-start-desktop)
7. [🖥️ Run Headlessly on a Server (No Desktop)](#️-run-headlessly-on-a-server-no-desktop)
8. [⚙️ How the Scraper Works](#️-how-the-scraper-works)
9. [🗃️ Project Structure](#️-project-structure)
10. [🔍 Searching Your Library](#-searching-your-library)
11. [🛠️ Troubleshooting](#️-troubleshooting)
12. [❓ FAQ](#-faq)
13. [🤝 Contributing](#-contributing)
14. [⚖️ Legal Notice and Respectful Use](#️-legal-notice-and-respectful-use)
15. [💌 Final Words](#-final-words)

---

## ✨ What Is This Project?

This repository has **two parts that work together**:

| Part                             | What it is                                                                                       | Why it matters                                                     |
| -------------------------------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------ |
| 📄 **The documents**             | PDFs from Vishay's online literature library, stored in `PDFs/`                                  | Read, search and reference them anywhere, with or without internet |
| 🤖 **The collector (`main.py`)** | A Python + Playwright program that walks the entire library page by page and downloads every PDF | Keeps your collection complete and up to date with one command     |

The library at `vishay.com/en/how/onlineliterature/online-libraries/` lists **thousands of entries** across every product category. Many documents appear several times (once per product category they apply to), so the collector is careful to **download each document only once**. 🧠

---

## 🗂️ What You Will Find Inside

Vishay's library is organized by **product category** and **document type**. The collection covers both halves of the electronics world:

### 🔌 Semiconductors

- 🧱 Die and Wafer
- 🔺 Diodes and Rectifiers (Schottky, Zener, TVS, Silicon Carbide, Ultrafast Recovery, Power Rectifiers…)
- 🔁 Discrete Thyristors
- 🧠 ICs — Power and Linear
- ⚡ MOSFETs (including automotive and Silicon Carbide MaxSiC™)
- 💡 Optoelectronics (optical sensors, LEDs, optocouplers…)
- 🔋 Power Modules

### 🧲 Passive Components

- 🔋 Capacitors (tantalum, film, ceramic, aluminum electrolytic, DC-link, snubber…)
- 🌀 Magnetics (inductors, transformers)
- 🎚️ Resistors (thin film, metal film, MELF, power, panel potentiometers…)
- 📡 Sensors
- 🧰 Other Components (fuses, igniters, and more)

---

## 🧭 Documentation Types Explained

Not all documents are the same! Knowing what each type is for will save you hours. ⏱️

| 📄 Document Type                      | 🎯 Best used as a…         | 💡 Typical question it answers                           |
| ------------------------------------- | -------------------------- | -------------------------------------------------------- |
| **Application Notes**                 | 📘 Manual / how-to guide   | "How do I design this part into my circuit?"             |
| **Technical Notes**                   | 📗 Deep-dive reference     | "Why does this component behave this way?"               |
| **White Papers**                      | 🎓 Learning material       | "What are the big trends and design strategies?"         |
| **Package Drawings**                  | 📐 Mechanical spec         | "What are the exact dimensions of this package?"         |
| **Pad Guidelines**                    | 🧩 PCB layout spec         | "What land pattern should I draw on my board?"           |
| **Packaging Information**             | 📦 Manufacturing spec      | "How is it shipped — tape, reel, orientation?"           |
| **Product Literature**                | 🗞️ Overview / catalog      | "Which families does Vishay offer for this job?"         |
| **General Information**               | 📚 Reference guide         | "What are the characteristics to consider?"              |
| **Reliability Data**                  | 🛡️ Quality spec            | "How long will it last under stress?"                    |
| **Quality Info**                      | ✅ Compliance reference    | "What quality standards are followed?"                   |
| **Lead Free**                         | 🌱 Environmental reference | "Is it RoHS / lead-free compliant?"                      |
| **Agency Certificates and Approvals** | 🏅 Certification proof     | "Is this part approved by the right safety agency?"      |
| **Ordering Info / Cross Reference**   | 🛒 Purchasing aid          | "What is the exact part number? What can replace it?"    |
| **Markings**                          | 🏷️ Identification guide    | "What does the code printed on this part mean?"          |
| **FAQ / Glossary / Tech Tip**         | 🙋 Quick help              | "What does this term mean? What is the quick fix?"       |
| **Support Tools / Instructions**      | 🧰 Tools & procedures      | "How do I use this calculator or follow this procedure?" |

---

## 🏆 20 Benefits of Having These Docs

Here is why keeping this library close is a **genuine upgrade** to your engineering life. 🌈

1. 📴 **Work offline anywhere** — on a plane, in a lab with no Wi-Fi, in a workshop in the mountains. Your reference library comes with you.
2. ⚡ **Instant access** — open a file in a millisecond instead of waiting for a slow website to load.
3. 🔒 **Protection against disappearing links** — manufacturers reorganize websites and retire documents. Your copy stays exactly as it was.
4. 🧪 **Faster prototyping** — pin assignments, absolute maximum ratings and typical circuits are one search away.
5. 🎓 **A free, world-class textbook** — application notes and white papers teach real-world design that classrooms rarely cover.
6. 🛠️ **Quicker repairs** — identify markings, find equivalent parts and confirm ratings before you solder.
7. 🔍 **Powerful full-text search** — search every document at once with tools like `grep`, `pdfgrep` or the included Python examples.
8. 📐 **Accurate PCB design** — package drawings and pad guidelines help you build correct footprints the first time.
9. 🏭 **Smoother manufacturing handoff** — packaging, tape-and-reel and orientation documents help production teams avoid costly mistakes.
10. 🛡️ **Safer, more reliable designs** — reliability data and absolute maximum ratings help you design with confidence margins.
11. ✅ **Easier compliance** — lead-free statements, quality information and agency certificates are on hand for audits.
12. 💰 **Smarter component selection** — compare families side by side from product literature without opening dozens of browser tabs.
13. 🔁 **Better part substitution** — cross-reference documents help you find alternatives when a part is out of stock.
14. 👩‍🏫 **Ready-made teaching material** — teachers can assign real datasheets and application notes as lab reading.
15. 🧑‍🤝‍🧑 **A shared team reference** — everyone reads the same version of a document, which reduces "it worked on my machine" confusion.
16. 🗃️ **A stable audit trail** — keep the exact document revision you designed against, even if the website updates later.
17. 🧠 **Better learning through browsing** — wander through documents on topics you have never explored and discover new ideas.
18. 🌍 **Access for everyone** — people with slow, expensive or unreliable internet can benefit just as much as anyone else.
19. 🤖 **A foundation for new tools** — build search engines, chatbots, part finders or study guides on top of a clean local library.
20. ⏳ **Time saved, stress reduced** — fewer searches, fewer broken links, more time actually creating things. 💚

---

## 📖 How to Use These Docs

Think of this library as **three tools in one**: a manual, a reference guide and a specification vault. 🧰

### 📘 1. Use Them Like Manuals

Manuals teach you _how to do something_. Reach for these when you are **learning or building**:

- 🧭 **Start with Application Notes.** Search the `PDFs/` folder for words like `designing`, `application`, or the part family you are using.
- 🧪 **Follow the recipe.** Many notes include sample schematics, component values and layout advice you can copy as a starting point.
- 📝 **Read White Papers for the big picture** before choosing a design direction.
- 🔁 **Re-read as you build.** A second reading after your first prototype often reveals details you missed.

> 💡 **Example:** Designing a proximity sensor? Search for `vcnl` and read the _"Designing the … Into an Application"_ notes before you draw your schematic.

### 📗 2. Use Them Like a Reference Guide

Reference guides are for **looking things up quickly**. Reach for these when you already know what you are doing and just need a fact:

- 🔎 **Search by part number or keyword** (see [Searching Your Library](#-searching-your-library)).
- 📊 **Check the numbers that matter:** voltage, current, power, temperature and tolerance ratings.
- 🏷️ **Decode markings and part numbers** with ordering and marking documents.
- 📚 **Look up unfamiliar terms** in glossaries and FAQs.

> 💡 **Example:** Found an unlabeled SMD diode? Check marking and package documents to narrow down what it could be.

### 📐 3. Use Them Like a Specification Vault

Specifications are **the rules your design must obey**. Treat these as your source of truth:

- 📏 **Mechanical specs:** package drawings and case outlines give exact dimensions for footprints and enclosures.
- 🧩 **Layout specs:** recommended land patterns tell you how big pads should be and how to space them.
- 📦 **Packaging specs:** carrier tape, reel and orientation documents tell assembly lines how parts arrive.
- 🛡️ **Quality specs:** reliability and quality documents define how the parts are tested and guaranteed.

> 💡 **Example:** Before ordering PCBs, compare your footprint against the _Recommended Land Pattern_ document for the exact package. Catching a mistake here costs minutes; catching it after fabrication costs weeks.

### 🧑‍🤝‍🧑 Who Benefits Most?

| 👤 You are a…                       | 🎁 How this library helps you                                              |
| ----------------------------------- | -------------------------------------------------------------------------- |
| 🎓 **Student**                      | Learn from real industry documents instead of simplified textbook examples |
| 🛠️ **Hobbyist / maker**             | Pick the right part, avoid smoking components, and fix old gear            |
| 👩‍💻 **Embedded / hardware engineer** | Build footprints, verify ratings and design reliable circuits              |
| 🏭 **Manufacturing engineer**       | Prepare assembly with accurate packaging and orientation data              |
| 🛒 **Purchasing / supply chain**    | Verify part numbers, find equivalents and confirm compliance               |
| 🔧 **Repair technician**            | Identify components and confirm replacement specs offline                  |
| 👨‍🏫 **Teacher / trainer**            | Hand out authentic reading material and lab references                     |
| 🤖 **Developer / data person**      | Build search, classification or learning tools on a clean corpus           |

---

## 🚀 Quick Start (Desktop)

Got a normal computer with a screen? This is the fastest path. 🏃‍♂️

```bash
# 1️⃣ Clone the repository
git clone --depth 1 https://github.com/PrajwalKoirala638/vishay-com-documentation
cd vishay-com-documentation

# 2️⃣ Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate

# 3️⃣ Install the Python packages
pip install playwright

# 4️⃣ Download the Chromium browser used by Playwright
playwright install chromium

# 5️⃣ Run the collector
python3 main.py
```

🎉 **That's it!** Watch the console: you will see every page, every link and every download described in friendly, detailed log messages. New PDFs appear in the `PDFs/` folder as they are downloaded.

> ⏸️ **Stop any time with `Ctrl + C`.** Run the script again later and it **resumes exactly where it left off**.

---

### 🖥️ Run Headlessly on a Server (No Desktop)

Running on a cloud server, Raspberry Pi or any machine without a screen? No problem! 🌐

```bash
# Install required applications
sudo apt-get install bash git ghostscript coreutils util-linux findutils grep sed gawk psmisc openssh-client ca-certificates python3 python3-pip python3-venv python3-lxml python3-psutil iputils-ping xvfb nodejs qpdf -y

# Clone the repository
git clone --depth 1 https://github.com/PrajwalKoirala638/vishay-com-documentation

# Enter the folder
cd vishay-com-documentation

# Create a virtual environment
python3 -m venv .venv

# Activate the virtual environment
source .venv/bin/activate

# Install the Python packages required by the project.
pip install -r requirements.txt

# Install the required Python packages
pip install playwright pymupdf

# Install Playwright system dependencies
playwright install --with-deps

# Install Playwright Chromium
playwright install chromium

# Run the script
python3 main.py

# Optional virtual framebuffer fallback:
xvfb-run -a python3 main.py
```

🧐 **What do these extras do?**

| 📦 Package             | 🎯 Purpose                                                                                               |
| ---------------------- | -------------------------------------------------------------------------------------------------------- |
| `xvfb`                 | 🖼️ A virtual screen, so a browser can run even when no monitor exists (the optional `xvfb-run` fallback) |
| `ghostscript` & `qpdf` | 🗜️ Tools for inspecting, repairing and compressing PDF files                                             |
| `pymupdf`              | 📄 A fast Python library for reading and searching PDFs                                                  |
| `python3-venv`         | 🧪 Keeps this project's Python packages separate from the rest of your system                            |
| `nodejs`               | 🧩 Required by Playwright's driver in some environments                                                  |

> 💡 **Tip for long runs:** use `tmux` or `screen` (or `nohup python3 main.py &`) so the collector keeps running after you close your SSH session. 🔌

---

## ⚙️ How the Scraper Works

`main.py` is a single, carefully commented Python file. Here is what happens when you run it, step by step: 👣

1. 🌐 **Opens the Vishay literature library** in a headless Chromium browser using Playwright.
2. 🍪 **Clears the cookie-consent banner** so it can't block the page's buttons.
3. 📏 **Selects 100 rows per page** to cut the number of pages dramatically.
4. 🔗 **Collects every document link** on the current page and removes duplicates.
5. 🗃️ **Checks the database first** — documents already processed are skipped _without even visiting them_.
6. 🔀 **Follows redirects** from short links like `/doc?47252` to the real PDF address.
7. 🕵️ **Verifies it is truly a PDF** using the response type _and_ the `%PDF-` file signature — never just the file extension.
8. 🏷️ **Names the file from the final PDF URL** (for example `ai-servers-wp-cn.pdf` becomes `ai_servers_wp_cn.pdf`).
9. 🛑 **Skips the download if the file already exists**, cancelling the request before the PDF is transferred.
10. 💾 **Writes safely** to a temporary file first, validates it, then moves it into place so you never see half-downloaded PDFs.
11. ⏭️ **Clicks "Next"** and repeats until the last page.
12. 🧹 **Optimizes the database** and prints a detailed summary.

### 🌟 Key Features

| ✨ Feature                    | 📝 What it means for you                                                          |
| ----------------------------- | --------------------------------------------------------------------------------- |
| ♻️ **Resumable**              | Interrupted? Just run it again. Nothing completed is lost                         |
| 🚫 **No duplicates**          | The same PDF is never saved twice, even if its URL is written differently         |
| 🏷️ **Stable filenames**       | The same PDF always gets the same name on every run                               |
| 🔐 **No overwriting**         | Existing files are never replaced                                                 |
| 🧾 **One tiny database**      | A single `scraper.db` file tracks progress — no extra clutter                     |
| 🪵 **Console-only logging**   | Rich DEBUG logs on screen, no log files filling your disk                         |
| 🛟 **Fault tolerant**          | One broken document never stops the whole run; failed items are retried next time |
| 🔄 **Browser crash recovery** | If the browser dies, it restarts and continues from the same page                 |
| 🐢 **Polite and efficient**   | Skips known documents and reuses responses to minimize network traffic            |

### 🏷️ Filename Rules

Filenames are generated from the **final PDF URL** (never from the page title):

| 🌐 Original URL filename | 💾 Saved as            |
| ------------------------ | ---------------------- |
| `ai-servers-wp-cn.pdf`   | `ai_servers_wp_cn.pdf` |
| `Power-Density.PDF`      | `power_density.pdf`    |
| `thermal limits.pdf`     | `thermal_limits.pdf`   |
| `document__name.pdf`     | `document_name.pdf`    |

Only lowercase letters, digits and single underscores are used, and names never start or end with an underscore. If two _different_ PDFs share the same base name, the second one gets a short, stable hash suffix (for example `a_b_38bacb50.pdf`) so nothing is ever overwritten.

### 📊 Database Statuses

Each document in `scraper.db` is in one of these states:

| Status        | Meaning                                                     |
| ------------- | ----------------------------------------------------------- |
| `pending`     | Discovered but not processed yet ⏳                         |
| `downloading` | PDF found and being saved 📥                                |
| `downloaded`  | Saved successfully ✅                                       |
| `not_pdf`     | The link is not a PDF, so it is never visited again 🚫      |
| `failed`      | Something went wrong; it will be retried on the next run 🔁 |

---

## 🗃️ Project Structure

```text
vishay-com-documentation/
│
├── 🐍 main.py          # The collector (Playwright + SQLite)
├── 🗃️ scraper.db       # Progress database (created automatically)
├── 📋 requirements.txt # Python dependencies
├── 📖 README.md        # You are here!
└── 📁 PDFs/            # The documentation library
    ├── ai_servers_wp_cn.pdf
    ├── thermal_limits.pdf
    └── ...
```

> 📝 `scraper.db` and `PDFs/` are created automatically on the first run.

---

## 🔍 Searching Your Library

A library is only as useful as your ability to **find things in it**. Here are friendly ways to search. 🔦

### 🏷️ Search by filename

```bash
# List every PDF whose name mentions "mosfet"
ls PDFs | grep -i mosfet

# Count how many PDFs you have
ls PDFs | wc -l
```

### 📄 Search inside PDFs with Python

This uses `pymupdf`, which is already part of the headless setup above:

```python
import pathlib
import pymupdf  # PyMuPDF

search_term = "reverse recovery"  # 👈 change this to anything you like

for pdf_path in sorted(pathlib.Path("PDFs").glob("*.pdf")):
    with pymupdf.open(pdf_path) as document:
        for page_number, page in enumerate(document, start=1):
            if page.search_for(search_term):
                print(f"{pdf_path.name} — page {page_number}")
```

### 🗃️ Ask the database questions

SQLite is built into Python, and the command-line tool is a handy extra (`sudo apt-get install sqlite3`):

```bash
# How many documents are in each state?
sqlite3 scraper.db "SELECT status, COUNT(*) FROM documents GROUP BY status;"

# Which documents failed and will be retried?
sqlite3 scraper.db "SELECT document_url FROM documents WHERE status = 'failed';"

# What is the biggest file in the library?
sqlite3 scraper.db "SELECT filename, file_size FROM documents ORDER BY file_size DESC LIMIT 5;"
```

### 🗜️ Optional: shrink the library

If disk space is tight, tools like **Ghostscript** (`gs`) and **qpdf** — both included in the headless install — can compress or repair PDFs. Keep an untouched copy of anything you must preserve exactly. 📦

---

## 🛠️ Troubleshooting

| 😕 Problem                                | 💡 Solution                                                                                                                        |
| ----------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| ⏱️ **Click on "Next" times out**          | A cookie banner may be covering the button. The collector clears it automatically; make sure you are running the latest `main.py`  |
| 🖥️ **Browser fails to start on a server** | Run `playwright install --with-deps`, or try the `xvfb-run -a python3 main.py` fallback                                            |
| 🔌 **Network errors or timeouts**         | Just run the script again. Temporary failures are retried and failed items are picked up next time                                 |
| 🧩 **"Executable doesn't exist" error**   | Run `playwright install chromium` inside your activated virtual environment                                                        |
| 🐍 **`ModuleNotFoundError`**              | Activate the environment with `source .venv/bin/activate` and reinstall the packages                                               |
| 📉 **Nothing new downloads**              | 🎉 That usually means your library is already complete! Check the summary at the end of the run                                    |
| 🔒 **"database is locked"**               | Make sure only one copy of the script is running at a time                                                                         |
| 🧹 **Want a completely fresh start?**     | Delete `scraper.db` (and optionally `PDFs/`) and run again. Existing PDFs with matching names are recognized and not re-downloaded |

---

## ❓ FAQ

**🤔 Is it safe to stop the script in the middle?**
Yes! Press `Ctrl + C` at any time. Completed downloads and database records are kept, and unfinished temporary files are cleaned up on the next start.

**📦 How big will the library be?**
The library contains thousands of documents, so plan for **several gigabytes** of free disk space and check `PDFs/` size occasionally with `du -sh PDFs`.

**🔄 How do I update my collection when Vishay publishes new documents?**
Simply run `python3 main.py` again. Known documents are skipped instantly, and only new ones are downloaded. 🆕

**🧾 Why does the website say thousands of entries but I have fewer files?**
Many documents are listed multiple times — once for each product category they cover. The collector recognizes these repeats and saves each document **once**.

**🌍 Does it work on Windows or macOS?**
Yes! Python and Playwright are cross-platform. The headless `apt-get` instructions are for Debian and Ubuntu; on other systems use your own package manager and the same Python steps.

**⚖️ Are the documents mine to share?**
Please read the [legal notice](#️-legal-notice-and-respectful-use) below.

---

## 🤝 Contributing

Contributions of every size are welcome! 🎈

- 🐛 **Found a bug?** Open an issue and include the console output around the error.
- 💡 **Have an idea?** Open an issue and describe the problem it would solve.
- 🔧 **Want to improve the code?** Fork the repository, create a branch, make your change, and open a pull request.
- 📖 **Improve the docs?** Fixing a typo or adding a helpful example is a real contribution. 🙌

When contributing code, please keep the project's style: **clear full-word names, helpful comments, and graceful error handling.**

---

## ⚖️ Legal Notice and Respectful Use

> 🙏 Please read this section.

- 🏢 **All documents belong to Vishay Intertechnology, Inc.** and their respective copyright holders. Vishay and its product names are trademarks of their owners.
- 🤷 This project is **independent**. It is **not affiliated with, endorsed by, or sponsored by Vishay**.
- 🎓 The collection is intended for **personal, educational and engineering reference use**.
- 📜 Before redistributing documents, review **Vishay's website terms of use** and applicable copyright law. The authoritative, always-current versions of every document live at [vishay.com](https://www.vishay.com/).
- 🐢 Be a good web citizen: do not run many copies of the collector at once, and do not remove its built-in efficiency features (skipping known documents, reusing responses, retry limits).
- ⚠️ Always verify critical specifications — especially for safety-related designs — against the **latest official document** from the manufacturer.

---

## 💌 Final Words

Great electronics are built on **great information**, and great information should be **easy to reach, easy to search, and available to everyone**. 🌍

If this library helps you finish a project, pass an exam, repair a beloved device, or ship a product, then it has done its job. 💚

⭐ **If you find this useful, please star the repository** — it helps others discover it!

Happy building! 🔧⚡🚀

---

<div align="center">

**Made with ❤️ for makers, students and engineers everywhere**

_📚 Learn • 🔨 Build • 🔁 Share_

</div>
