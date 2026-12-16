<h1 align="center">⏰ temps</h1>
<p align="center">A free & open-source CLI time-tracking tool that allows you to make punch-clock entries for daily work time to keep track of overtime balances including functionality for showing stats and exporting Excel timesheets.<br/>I built this very simple tool to accomodate my personal need for such a program and decided to share in case anyone else finds it useful.</p>
<div align="center">
    <a href="https://github.com/maxschroen/temps"><img src="https://img.shields.io/github/stars/maxschroen/temps" alt="Stars Badge"/></a>
    <a href="https://github.com/maxschroen/temps/network/members"><img src="https://img.shields.io/github/forks/maxschroen/temps" alt="Forks Badge"/></a>
    <a href="https://github.com/maxschroen/temps/pulls"><img src="https://img.shields.io/github/issues-pr/maxschroen/temps" alt="Pull Requests Badge"/></a>
    <a href="https://github.com/maxschroen/temps/issues"><img src="https://img.shields.io/github/issues/maxschroen/temps" alt="Issues Badge"/></a>
    <a href="https://github.com/maxschroen/temps/graphs/contributors"><img alt="GitHub contributors" src="https://img.shields.io/github/contributors/maxschroen/temps?color=2b9348"></a>
    <a href="https://github.com/maxschroen/temps/blob/main/LICENSE"><img src="https://img.shields.io/github/license/maxschroen/temps?color=2b9348" alt="License Badge"/></a>
</div>
<h4 align="center">Attributions</h4>
<p align="center"><a href="https://github.com/kazhala/InquirerPy">InquirerPy</a> - <a href="https://duckdb.org/">DuckDB</a> - <a href="https://pandas.pydata.org/">pandas</a></p>


## Contents
- [Limitations](#limitations)
- [Changelog](#changelog)
- [Requirements](#requirements)
- [Installation](#installation)
- [How To Use](#how-to-use)
- [How It Works](#how-it-works)
- [Development](#development)

## Limitations
This tool has certain limitations due to the way it was designed to accomodate my personal time-tracking needs, including the following:
- 1 entry per day (entries are timeboxed per day)
- No mixed entries (e.g. 4h work, 4h sick)
- No entries for future days
- Automatic break time deduction
- No support for previous overtime time balances
- Only 5 types of entries:
  - **Work**: Regular working day 
  - **Vacation**: Vacation / PTO days
  - **Public / Company Holiday**: Country public holidays or days like Christmas or New Years where you might get PTO from your employer
  - **Sick Leave**: PTO during sickness
  - **Overtime Compensation**: Days taken off with the accrued overtime balance

## Changelog

#### v1.3.0
- "Config - Accent Color": pick the highlight color of the UI from 13 colors or enter your own `#rrggbb` color, with a live preview

#### v1.2.0
- Dashboard above the main menu: total balance with a 12-week trend, progress of the current week, today's status and warnings for missing entries / forgotten clock outs
- Punch clock commands: `temps in`, `temps out` (optionally with a `HH:MM` time) and `temps status` (`--short` for a single line, e.g. for shell prompts)
- "Entry - Fill Missing": add the same type (and times) for many missing days at once, e.g. a whole vacation
- New entries suggest your usual clock in / clock out times
- "Entry - Delete" to remove entries
- Automatic daily backups of the database and the config in `res/backups/` (the newest 14 are kept)

#### v1.1.0
- Restructured into a `temps` package (`src/temps/`) with tests; run it via `uv run temps` (`uv run main.py` keeps working)
- New terminal UI based on [rich](https://github.com/Textualize/rich); press `Esc` in any workflow to go back to the main menu
- Fixed: editing a vacation / holiday / sick leave entry into a work entry failed (balance was computed from an empty value)
- Fixed: editing an entry did not update its break time and did not preselect the current event type
- Fixed: editing the configuration removed config keys unknown to temps
- Fixed: negative balances were displayed wrongly (e.g. -75 min as "-2h 45min")
- Fixed: "Stats - Show" crashed when there were no entries yet
- Fixed: wrong / inconsistent validation messages for weekly hours and daily break
- Fixed: overlapping spinners during the export
- A database with an unexpected structure is never touched anymore: temps exports a CSV copy and stops instead of suggesting to delete it
- The config file is written atomically; names may contain non-ASCII characters
- Total times are shown in hours (e.g. "2,695h 15min") instead of approximate years / months / weeks
- Excel export: real date cells, a "Day" column and the balance in minutes; pandas is no longer required

<details>
  <summary>Older Versions</summary>
  <h4>v1.0</h4>
  <ul>
    <li>Initial release</li>
  </ul>
</details>

## Requirements
- [macOS Sequoia](https://www.apple.com/macos/macos-sequoia/) (tested for 15.X)
  - might work on other Unix-like operating systems but unconfirmed so far
- [uv](https://github.com/astral-sh/uv)

## Installation
After installing all hard [requirements](#requirements), the simplest way to get the script is to clone the repository and then install the required packages via a Python environment.

1. Clone the repository.
```bash
# Clone using web url
git clone https://github.com/maxschroen/temps.git
# OR clone using GitHub CLI
gh repo clone maxschroen/temps
# Navigate to project folder
cd temps
```

2. Install dependencies.
```bash
uv sync
```

## How To Use
To run the script, simply navigate to the root of the repository after performing the installation steps and run:

```bash
# Navigate to project directory
cd <PATH/TO/GITHUB_REPO>/temps
# Start temps
uv run temps
```

The script will give you prompts to walk you through the process.

### Punch Clock Commands
Instead of entering times afterwards, you can clock in and out as you go:

```bash
uv run temps in            # clock in now (or: temps in 08:15)
uv run temps out           # clock out now (or: temps out 17:30)
uv run temps status        # dashboard: balance, this week, today
uv run temps status -s     # one line: ⏱ +61h 30min · in since 08:05 · leave 16:50
```

These commands never prompt, so `temps status -s` can also be used in a shell prompt or a menu bar tool.

### Shortcut
In case you want to make the utility available via a one-word command, follow these instructions.

1. Create alias for application by pasting the following into your shell config (.zshrc, .bashrc, etc.)
  ```bash
  alias temps='uv run --directory=<PATH/TO/GITHUB/REPO>/temps temps' # replace with your own path
  ```

2. Quit and reopen your shell or set the shell config active via following command:
```bash
source <YOUR_SHELL_CONFIG> # replace with your own file path e.g. ~/.zshrc or ~/.bashrc
```

Existing aliases using `main.py` keep working.

## How It Works
- **Entries**: one per day. A work entry stores clock in / clock out; the break is accounted for by expecting more time at work (40h / 5 days + 45min break = 8h 45min between clock in and clock out), not by subtracting it from the clocked time.
- **Balance**: work days count `clocked - expected`, overtime compensation days count `-expected`, vacation / holidays / sick leave are neutral. Every entry stores its own expected minutes, so changing the configuration never changes past entries.
- **Missing entries**: configured work days between the start date and today without an entry.
- **Clocked in**: `temps in` creates today's work entry without a clock out time. It counts towards the balance once you clock out (`temps out` or "Entry - Edit").
- **Backups**: on every start (at most once per day) the database and the config are copied to `res/backups/<date>/`; the newest 14 backups are kept. To restore one, quit temps and copy the files back into `res/`.
- **Data**: `res/temps.duckdb` (entries) and `res/user_config.json` (configuration) in the repository folder, both gitignored. Exports go to `out/`, error logs of unexpected errors to `logs/`. Set `TEMPS_HOME` to use a different folder containing `res/`, `out/` and `logs/`.

### Project Structure
```
src/temps/
├── cli.py          # startup, main menu and workflows; turns errors into messages and exit codes
├── prompts.py      # InquirerPy prompts and input validation
├── tui.py          # rich output: title, spinners, entry / config / stats panels
├── timesheet.py    # domain logic: entries, balances, punch clock, missing dates, stats
├── backup.py       # daily backups of res/
├── database.py     # DuckDB persistence and schema validation
├── user_config.py  # user configuration (JSON)
├── export.py       # Excel timesheet export
├── config.py       # static values and data locations
└── utils.py        # parsing / formatting helpers
tests/              # pytest suite, never touches res/
```

## Development
```bash
uv sync                  # install runtime + dev dependencies
uv run pytest            # tests
uv run ruff check .      # lint
uv run ruff format .     # format
```
