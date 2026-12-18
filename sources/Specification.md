# Specification: ACOPOS Parameter and Error Search

## 1. Purpose

A Python script (`sources/generate_acopos_parameter_list.py`) downloads ACOPOS documentation from the B&R
Automation Help (version 6 by default, configurable), downloads both EN and DE, enriches them, and
generates one searchable HTML file (`build/acopos_reference.html` by default) containing both languages' parameter and error lists
and local copies of the sections "ACOPOS drive functions" and "ACOPOS Error Texts", including
their HTML, CSS, JavaScript, and images.

Motivation: The online help spreads the information across more than 1000 individual pages, is only
usable online, and shows NC constants without their numeric values.

## 2. Data Sources

The Automation Help is a single-page application. The HTML contents are **not** delivered under the
fragment URL but loaded via a JSON API.

### 2.1 Content API (verified)

```
PUT https://help.br-automation.com/api/v1/content/path
Content-Type: application/json

{"id":"","lang":"EN","version":"6","path":"<relative path>"}
```

Response (JSON):

| Field    | Meaning                                            |
|----------|----------------------------------------------------|
| `id`     | internal content ID                                |
| `html`   | complete HTML document of the help page            |
| `text`   | plain text variant                                 |
| `css`    | additional CSS information (usually empty)         |
| `js`     | additional JS information (usually empty)          |
| `level`  | numeric tree level                                 |
| `error`  | error information                                  |

The `path` corresponds to the part of the UI URL after `#/<lang>/<version>/`.

### 2.2 Required Paths

| Purpose               | `path`                                                        |
|-----------------------|---------------------------------------------------------------|
| Parameter overview    | `ncsoftware/acp10_parameter/acp10_parameter_nach_nummern.htm`  |
| Parameter detail page | `ncsoftware/acp10_parameter/html/<name>.htm` (from overview)   |
| NC constants          | `libraries/ncglobal/dataconst/ncconstants.html`                |
| Missing NC constants  | `sources/repair/NcGlobal.h` |

## 3. Structure of the Source Pages

### 3.1 Overview Page

Contains a table `table.nolines_tab`; each row is a link:

```html
<td class="content-level0 odd">
  <p><a href="#/en/6/ncsoftware/acp10_parameter/html/safemc_status.htm">
     4 - UDINT - SAFEMC_STATUS: SafeMOTION: Status</a></p>
</td>
```

The link text follows this pattern:

```
<ID> - <data type> - <define>: <title>
```

The language and version segments in links vary with the active language and selected `--version` value;
the examples in this section use EN/version 6.

The data type may contain additional information and spaces, e.g. `DINT (internal I4+R4)`.
It is therefore captured up to the separator before `define`; for the heading and filtering, only
the base type before the first opening parenthesis is used.

Suggested regex:
`^\s*(?P<id>\d+)\s*-\s*(?P<datatype>.+?)\s*-\s*(?P<define>\w+)\s*:\s*(?P<title>.+)$`

If the text does not match the pattern, store the raw text as the title, use ID `-1` and empty
overview metadata, and log a warning. The detail page may still provide parsed metadata; generation
does not abort for an unrecognized overview row.

### 3.2 Parameter Detail Page (example `cmd_phasing.htm`)

```html
<h1>334: Motor: Phasing: Command</h1>
<table class="parameter_tab font-std">
  <tr><td><p><b>Define:</b></p></td>     <td><p>CMD_PHASING</p></td></tr>
  <tr><td><p><b>Access:</b></p></td>     <td><p>WR</p></td></tr>
  <tr><td><p><b>Unit:</b></p></td>       <td><p></p></td></tr>
  <tr><td><p><b>Data type:</b></p></td>  <td><p>UINT</p></td></tr>
  <tr><td><p><b>Value range:</b></p></td><td><p>ncSWITCH_ON, ncSWITCH_OFF</p></td></tr>
</table>
<p><b>Description:</b><br>See
   <a href="#/en/6/ncsoftware/acp10_drivefunctions/antriebsidentifikation/einphasen/einphasen_.html">
   Motor phasing</a><br></p>
```

The field list is **not fixed**. Labels that occur include: `Define`, `Access`, `Unit`,
`Data type`, `Value range`, `Default value`, `Cyclic`, `Note`, `Description`; German pages may use
`Beschreibung` for the description label.
The script must take over all label/value pairs generically, not only the known ones.

### 3.3 NC Constants (`ncconstants.html`)

Table rows with four columns:

```html
<tr>
  <td class="parameter_tab"><p class="pre"><a name="ncSWITCH_ON">ncSWITCH_ON</a></p></td>
  <td class="parameter_tab"><p class="pre"><span class="kwd">UINT</span></p></td>
  <td class="parameter_tab"><p class="dtr">0x0102</p></td>
  <td class="parameter_tab"><p class="dtl">Switch on</p></td>
</tr>
```

Columns: name, data type, value (decimal **or** hexadecimal `0x…`), description.

## 4. Processing Steps

1. **Load constants** → dictionary of `NcConstant` values indexed by name. Supplement missing
   `nc`-prefixed definitions from `sources/repair/NcGlobal.h`; retain documented metadata and leave
   the description empty for header-only constants.
   - Integer values are converted to both decimal and hexadecimal for the constants table.
     Negative numbers use signed hexadecimal notation (for example, `-0x1`).
   - Non-numeric source values are retained and logged; their numeric representations are unavailable.
   - For duplicate names with the same value: store once.
     For duplicate names with a different value: keep the first definition and emit a warning.
2. **Load overview** → list of all parameters (ID, data type, define, title, detail path).
3. **Load detail pages** (in parallel, see §7) → per parameter the field pairs + description block.
4. **Supplement from `sources/repair/Acp10par.h`** → add definitions not present in the overview,
   using the C comment as the description and `not documented` as the access mode. Link these
   parameters to downloaded drive-help pages that mention their complete define name; do not infer
   access rights from those mentions.
5. **Post-processing** (see §5).
6. **Render** the parameter and error lists and package them with the local help (see §6).

## 5. Post-Processing Rules

### 5.1 NC Constant Quickinfo

Known NC constant names in offline text show their decimal value, hexadecimal value, and meaning
from the NC constants table on hover or keyboard focus. Names are matched as complete identifiers;
unknown identifiers and attribute values are unchanged. The numeric values are not inserted into
parameter text, but remain searchable in the parameter list.

### 5.2 Links

- Links to `#/<lang>/<version>/ncsoftware/acp10_drivefunctions/…` and
  `#/<lang>/<version>/ncsoftware/acp10_errortext/…` are rewritten to corresponding virtual
  files within the embedded help archive. Links within these help trees are resolved locally.
- Links from the parameter and error lists to embedded drive functions open in a new browser tab.
- Embedded drive functions use `#f4f1ea` as their page background.
- Links to other parameter pages (`…/acp10_parameter/html/<name>.htm`) are rewritten into **internal**
  anchors of the generated file: `#param-<ID>`.
- Parameter links in the embedded help and error list also open the corresponding list entry. If
  the parameter is absent from the generated list, the link opens a search for its name and a warning
  is recorded.
- Help pages directly referenced by parameter details or the original embedded help are downloaded
  and embedded with their resources. Links to these pages open locally when the download succeeded;
  otherwise they remain online links and the download failure is reported. Pages linked only from
  the newly included targets are not recursively downloaded.
- Links to the ACP10 reference manual (`motion/reference_manual/acp10_index.html` and
  `ncsoftware/acp10/…`) remain online and those pages are not downloaded.
- Hovering over an internal parameter link shows its details in a preview that closes when the
  pointer leaves it. For search links, the preview lists matching parameters instead.
- All remaining Automation Help routes continue to point to the original help site using their
  language and version.
- Referenced CSS, JavaScript, and image assets in the local help trees, including CSS resource
  references, are downloaded and embedded; failed downloads are logged and reported in the output.
  Courier Prime font references from the B&R blob host are instead mapped to the licensed local
  copies in `sources/fonts/`, and the OFL license is included in the embedded archive.
  Optional `notice-symbol-info*.svg` assets are not fetched; their references are neutralized because
  these decorative symbols are not needed offline.
- The click interceptor `iframe-communicator.js` is not embedded into the local individual files,
  because it blocks normal browser navigation with `preventDefault()`. Missing relative links in
  downloaded help pages are removed; parameter-detail links can still point to a missing local page
  if that page could not be downloaded. Non-local SPA links point to the original help site.

### 5.3 HTML Sanitizing (Security)

The following are removed from the adopted HTML:
`<script>`, `<style>`, `<link>`, `<meta>`, `<iframe>`, `<object>`, `<embed>`, `<form>`
as well as all `on*` event handler attributes and `javascript:` URLs.

Allowed tags (whitelist): `p, br, b, strong, i, em, u, sub, sup, ul, ol, li, table, thead,
tbody, tr, th, td, a, span, div, code, pre, h2, h3, h4, img`.
Allowed source attributes: `href`, `title`, `class`, `colspan`, `rowspan`, `src`, and `alt`. `src`
is retained only for HTTPS URLs. `javascript:` links and links to the B&R blob-storage host are
removed, and recognized help routes are rewritten; other `href` schemes are not generally
filtered. `target` and `rel` are added to external Automation Help links when needed.

All values that do not originate from the HTML (title, define, IDs) are escaped during rendering.

## 6. Output: One HTML File

### 6.1 Hard Requirements

- **One searchable HTML file**: `acopos_reference.html` embeds the parameter list, error list and
  local help in English and German in a compressed archive. Identical resource contents are stored only once across both languages.
- Current Microsoft Edge and Google Chrome open the file directly without a server or additional
  files. Links outside the included help sections require a connection. Failed downloads and
  unavailable resources are reported.
- Embedded forms and frames and dynamically loaded resources are not supported by the offline
  viewer.
- Actual size, loading time and memory use depend on the downloaded source content.

### 6.2 Layout

The parameter list, error list, NC constants and drive help are selected using tab-styled
navigation buttons. The active button follows the displayed page, including internal links and
browser history.

A DE/EN control is always available at the top right. On first opening it selects German for a
German browser language and English otherwise; subsequent choices are stored where possible.
Switching retains the current page, search/filter values and open entries where corresponding
content exists. If the page or an open entry is unavailable in the requested language, the switch
is rejected with a notice. Links and history identify both language and location.

Right-clicking opens a context menu to copy the original Automation Help URL or open it in a new tab
of the current browser. Within a parameter or error entry the source is that entry's original page;
elsewhere in a list it is the original overview, and NC constants use the original constants page.
Embedded help pages map to their original source paths. URLs use the active language and help version.
Missing source paths and clipboard errors are reported. Opening original pages requires connectivity.

```
Header       : title, generation date, source version, number of parameters
Search bar   : text field (autofocus), match counter, "Clear" button
Filters      : data type (select), access RD only/WR only/RW (select)
Result list  : one row per parameter, expandable
```

The access filter selects parameters with only `RD`, only `WR`, or both access modes for `RW`.
An `RW` access value also represents both modes.

When their downloads succeed, the two entry points
`ncsoftware/acp10_drivefunctions/acopos_index.html` and
`ncsoftware/acp10_errortext/index.htm`, the pages linked from them, and their referenced
assets are embedded using virtual paths under `acopos_help/`. The download tree is temporary.
Failed page and asset downloads are logged and reported; the embedded tree may be incomplete.

### 6.3 Presentation of a Parameter

Each parameter is a `<details id="param-<ID>" class="param" data-…>` element:

- `<summary>`: `<ID> — <data type> — <define>: <title>`
- Expanded content: definition table (all label/value pairs) + description block,
  including NC constant quickinfos and preserved drive functions links.

Data attributes for the search:
`data-id`, `data-define`, `data-title`, `data-datatype`, `data-access`, `data-search`
(the latter = normalized full text from all fields, lowercase).

### 6.4 Search Behavior (inline JavaScript, no framework)

- Client-side filtering via `data-search`, case-insensitive.
- Multiple terms separated by spaces are combined with AND.
- A query consisting only of digits uses normal text filtering and sorts exact ID matches to the top.
- The prefixes `define:`, `id:`, `type:` select a field for targeted search. `define` and `type`
  comparisons use their source casing, while the query is lowercased, so those targeted searches can
  be case-sensitive in practice.
- Input is debounced by 150 ms.
- The search term is mirrored in the URL fragment (`#q=…`) so that searches can be linked.
- Keyboard: `/` focuses the search field, `Esc` clears it.
- Without an active search, all parameters are displayed (collapsed).

### 6.5 Error List

The embedded error list is generated from numeric `.htm`/`.html` detail pages under
`acopos_help/ncsoftware/acp10_errortext/html/`. Each expandable error shows its signed error code,
bracketed error number, error text, severity, and the complete detail content inline, including
description, reaction, and cause and remedy where available. References to other listed errors open
their entries in the list. Independent controls filter by error number (matching either displayed
number), error text, severity, and detail content. Filtering is case-insensitive and runs locally
in the generated page.

### 6.6 NC Constants

The navigation opens a separate searchable table of NC constants, including name, data type,
decimal value, hexadecimal value, and description. Search is case-insensitive, matches all
space-separated terms, and includes both displayed values and the unpadded hexadecimal value.
The search is retained in the URL fragment. Non-numeric source values are shown separately in
the description instead of being assigned a numeric value.

## 7. Non-Functional Requirements

- **Python** ≥ 3.10, type annotations, `argparse` CLI.
- **Dependencies**: `requests`, `beautifulsoup4`, `lxml`. To be documented in `requirements.txt`.
- **Concurrency**: `concurrent.futures.ThreadPoolExecutor`, default 8 workers, configurable.
- **Rate limiting**: configurable delay (default 100 ms) between content API requests; asset GET
  requests are not subject to this delay.
- **Retry**: up to 3 attempts with exponential backoff (0.5 and 1 second) for request, response,
  and API errors.
- **Cache**: HTML responses are optionally stored under a SHA-1 filename derived from language,
  help version, and content path. By default they are read and written; `--refresh` bypasses cache
  reads but replaces entries, while `--no-cache` bypasses both reads and writes.
- **Logging** via `logging` (INFO by default, `--verbose` for DEBUG), warnings for unknown
  constants, parse errors, and failed pages.
- **Robustness**: individual failed detail pages do not cause an abort; the parameter is included
  with the note "details not available". Exit code 0 on success,
  1 on invalid arguments or fatal failure in either language, 2 if > 5 % of the detail pages are missing in either language.

## 8. CLI

```
python sources/generate_acopos_parameter_list.py [options]

  -o, --output PATH      Output file (default: build/acopos_reference.html)
      --version VER      Help version (default: 6)
      --workers N        Parallel downloads (default: 8)
      --delay SEC        Delay per request (default: 0.1)
      --cache-dir PATH   Cache directory (default: .cache)
      --no-cache         Do not read or write the cache
      --refresh          Ignore cached entries and download them again
      --limit N          Process only the first N parameters (development/test)
  -v, --verbose          Debug logging
```

## 9. Current Module Structure

| Class / function | Task |
|---|---|
| `HelpClient` | API and asset access, retry, rate limit, cache |
| `NcConstant`, `ParameterRef`, `Parameter`, `ErrorEntry` | Parsed constants, overview references, parameter data, and error data |
| `parse_constants(source)` | Parse NC constants into `NcConstant` values |
| `parse_ncglobal_header(source)` | Parse `nc`-prefixed constants from `NcGlobal.h` |
| `add_missing_constants(constants, additions)` | Add header constants not documented by the help |
| `parse_overview(source)` | Parse overview into `ParameterRef` values |
| `parse_acp10par_header(source, lang)` | Parse parameter definitions and comments from `Acp10par.h` |
| `add_missing_parameters(parameters, additions)` | Add header parameters missing from the help overview |
| `parse_parameter(source, ref)` | Parse parameter fields and description |
| `parse_error_pages(help_dir)` | Parse numeric error pages from the local help tree |
| `sanitize_and_enrich(...)` | Sanitize fragments, rewrite links, and check constant names |
| `download_help_tree(client, output_dir)` | Download local help pages and assets |
| `render_html(parameters, lang, version)` | Generate the searchable HTML document |
| `render_errors(errors, lang, version)` | Generate the searchable error-list HTML document |
| `sources/offline_bundle.py` | Compress, deduplicate, and embed the virtual files in one HTML document |
| `sources/offline_viewer.js` | Open the embedded lists and help resources in the browser |
| `generate_language(args, lang)` | Generate one language's virtual files and issues |
| `main()` | Parse CLI options and bundle both languages into one file |

Data classes:

```python
from dataclasses import dataclass, field

@dataclass
class NcConstant:
    name: str
    datatype: str
    raw_value: str
    decimal: int | None
    description: str

@dataclass
class ParameterRef:
    id: int
    datatype: str
    define: str
    title: str
    source_path: str

@dataclass
class Parameter:
    id: int
    define: str
    title: str
    datatype: str
    access: str
    source_path: str
    fields: dict[str, str] = field(default_factory=dict)
    description_html: str = ""
    search_text: str = ""
    missing: bool = False
```

1. The generated file embeds the lists and successfully downloaded help resources. Links outside
  the included help sections require a connection.
2. Parameter 334 (`CMD_PHASING`) is included and shows
   `Value range: ncSWITCH_ON, ncSWITCH_OFF`, with values available in the quickinfo.
3. The link "Motor phasing" in parameter 334 opens the corresponding embedded help page.
4. Searching for `phasing` returns parameter 334; searching for `334` returns it as the first match.
   Hovering or focusing `ncSWITCH_ON` shows its value and meaning without expanding it in the text.
5. The number of parameters in the output matches the number of rows of the overview page.
6. Imported parameter fields/descriptions contain no executable `<script>`, `on*` event attributes,
   or `javascript:` links. The locally stored help pages contain the required JavaScript and CSS
   files and may keep those references.
7. When downloads succeed, help entry points and CSS/JavaScript/image assets are embedded under
   virtual paths; asset download failures are logged and reported in the output.
8. A second run with a populated cache produces a byte-identical file
   (apart from the generation timestamp).

## 11. Legal Notice

The contents originate from the B&R Automation Help and are protected by copyright.
The generated file identifies B&R Automation Help and the selected version in its header. Its
context menu provides links to original pages. It is intended exclusively for personal or internal use.
Redistribution is only permitted with the consent of B&R.
