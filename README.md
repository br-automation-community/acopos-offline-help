[![License: GPL v3](https://img.shields.io/badge/License-GPL%20v3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0) [![Made For B&R](https://github.com/hilch/BandR-badges/blob/main/Made-For-BrAutomation.svg)](https://www.br-automation.com)

# ACOPOS Offline Help Builder

Builds an offline ACOPOS reference from the B&R Automation Help: one self-contained HTML file
containing searchable parameter and error lists and local copies of the "ACOPOS drive functions"
and "ACOPOS Error Texts" sections in English and German. API responses are cached locally by default.

The online help spreads the information across more than 1000 individual pages, is only usable
while online, and shows NC constants without their numeric values. This tool collects and enriches
the pages, resolving NC constants to their numeric values and linking related parameter and help
content.

## Features

- Downloads the parameter overview, all parameter detail pages, and the NC constants via the
  Automation Help content API
- Shows an NC constant's decimal value, hexadecimal value, and meaning in a hover or keyboard-focus
  preview wherever it appears in the offline content
- Cross-links parameters and rewrites help links to the local copy
- Links header-only parameters with undocumented access to local drive-help pages mentioning their
  complete parameter name, without inferring access rights
- Opens drive help links from the parameter and error lists in a new browser tab
- Includes help pages directly linked from parameter details or the original embedded help;
  further pages linked only from those newly included targets remain online links
- Keeps links to the ACP10 reference manual online instead of embedding its pages
- Opens parameter links from the local help in the parameter list; when a target is not included,
  opens a search for its name instead
- Shows parameter details on hover over a parameter link; moving the pointer away closes the preview
- Client-side search plus filters for data type and access mode
- A searchable NC constants table with decimal and hexadecimal values
- A separate searchable error list with full descriptions, reactions, and remedies displayed inline;
  filterable by error number, error text, severity, and detail content
- Switch between German and English using the button at the top right. The current page, open
  entries and search filters are retained where their counterparts exist.
- Right-click a page or a parameter or error entry to copy its original Automation Help URL or open
  it in a new tab in the current browser. The URL uses the selected language and help version.
- Local response cache keyed by language, help version, and content path so repeated runs are fast

## Requirements

- Python 3.10 or newer
- Internet access to `help.br-automation.com`

## Quick start (Windows / PowerShell)

```powershell
.\run_acopos_parameter_list.ps1
```

The script creates the virtual environment `.venv` if it does not exist yet, installs the
dependencies from `requirements.txt`, and then runs the generator from the project directory.
After the HTML file is generated, it creates or updates a desktop shortcut for the reference.
Warnings and errors from the run, including Python and dependency-installation output, are also
recorded in `build/run_acopos_parameter_list.log` (appended on each run).
Additional arguments are forwarded to the Python script:

```powershell
.\run_acopos_parameter_list.ps1 --verbose
```

This enables detailed diagnostic logging. Both languages are always generated.

If script execution is blocked, allow it for the current session:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
```

## Manual setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python sources\generate_acopos_parameter_list.py
```

## Command line options

| Option | Default | Description |
|---|---|---|
| `-o`, `--output` | `build/acopos_reference.html` | Path of the generated bilingual HTML file |
| `--version` | `6` | Automation Help version |
| `--workers` | `8` | Number of parallel downloads |
| `--delay` | `0.1` | Delay in seconds between requests |
| `--cache-dir` | `.cache` | Directory for the response cache |
| `--no-cache` | off | Disable the cache |
| `--refresh` | off | Ignore cached entries and download again |
| `--limit` | – | Process only the first N parameters (useful for testing) |
| `-v`, `--verbose` | off | Verbose logging |

## Caching

API responses are cached in `.cache/` by default. Cache entries are keyed by language, help version,
and content path, so different languages and versions use separate responses. On later runs, valid
cached responses are reused to reduce network requests and speed up generation.

- Default: read cached responses when available and save newly downloaded responses.
- `--refresh`: ignore cached responses for this run, download them again, and update the cache.
- `--no-cache`: do not read from or write to the cache. All API content is fetched again, which
  requires network access and can make generation slower. Existing cache files are not deleted.

## Output

- `build/acopos_reference.html` – searchable parameter and error lists and local help in one file
- `.cache/` – cached API responses

Open the HTML file directly in a current version of Microsoft Edge or Google Chrome. No server
or additional files are required for the embedded content. Missing downloads are reported during
generation and via the warning icon in the reference; links outside the included sections still require
internet access. The generator uses temporary storage for help files and does not remove existing
copies in `build/acopos_help/`.
The Courier Prime font files used by the embedded help are bundled from `sources/fonts/`, so they
remain available offline even if the original help-server URLs are missing.
Missing archive resources detected while browsing are logged to the browser console rather than
displayed in the page; missing pages and other errors remain visible.
Embedded forms, frames, and dynamically loaded resources are not supported by the offline viewer.
On first opening, the browser language selects German or English (English is the fallback); subsequent
choices are saved where browser storage is available. If the corresponding page or open entry is
unavailable in the other language, the current language and page remain unchanged. The context menu
uses the original overview when right-clicking elsewhere in a list; NC constants use the original
constants page. Opening an original page requires internet access. Copying can be blocked by browser
clipboard permissions; the viewer reports failures. Existing older generated files are not removed.

## Internal tests

Run the tests from the project directory:

```powershell
python -m unittest discover -s tests
```

The browser tests additionally require Playwright and a local Edge or Chrome installation.

## Usage

For convenience, the PowerShell script creates a shortcut to the reference.

### ACOPOS Parameter list

![acopos parameter list](/doc/acopos_parameter_list.png)

![quickinfo_parameters](/doc/quickinfo_parameters.png)

### ACOPOS Errors

![acopos errors](/doc/acopos_errors.png)

### NC constants

Select **NC constants** to search names, data types, values, and descriptions. Negative values
are shown as signed hexadecimal numbers, for example `-1` as `-0x1`.

![nc constants](/doc/ncconstants.png)

![quickinfo_ncconstants](/doc/quickinfo_ncconstants.png)

### Context menu

You can access the original URL via the context menu (right-click).

![context_menu](/doc/context_menu.png)


## Exit codes

| Code | Meaning |
|---|---|
| `0` | Success |
| `1` | Invalid arguments, or overview page, NC constants or help tree could not be loaded for either language |
| `2` | More than 5 % of the parameters are incomplete in at least one language |

## Notes

- Depending on your internet speed and processing power, the script will run for a few minutes.

- The generated content originates from the B&R Automation Help and remains the property of
B&R Industrial Automation. This project only provides the tooling and is not affiliated with
or endorsed by B&R.


## License

GPL 3 – see [LICENSE](LICENSE).
