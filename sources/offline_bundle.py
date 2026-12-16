"""Build the embedded archive used by the offline ACOPOS reference."""

from __future__ import annotations

import base64
import gzip
import hashlib
import html
import json
import mimetypes
from pathlib import Path


def build_archive(files: dict[str, bytes]) -> dict[str, dict]:
    """Compress individual resources, storing identical content only once."""
    entries: dict[str, dict[str, str]] = {}
    data: dict[str, str] = {}
    for path, content in sorted(files.items()):
        digest = hashlib.sha256(content).hexdigest()
        if digest not in data:
            data[digest] = base64.b64encode(gzip.compress(content, compresslevel=9, mtime=0)).decode("ascii")
        mime = mimetypes.guess_type(path)[0] or "application/octet-stream"
        entries[path] = {"hash": digest, "mime": mime}
    return {"files": entries, "data": data}


def render_offline_reference(
    files: dict[str, bytes], lang: str | None = None, issues: list[str] | None = None, *, version: str = "6"
) -> str:
    """Render one self-contained HTML document from virtual files."""
    archive = json.dumps(build_archive(files), ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    viewer_script = Path(__file__).with_name("offline_viewer.js").read_text(encoding="utf-8")
    german = (lang or "EN").upper() == "DE"
    title = "ACOPOS Referenz" if german else "ACOPOS Reference"
    parameters = "Parameter" if german else "Parameters"
    errors = "Fehler" if german else "Errors"
    constants = "NC-Konstanten" if german else "NC constants"
    help_label = "Antriebshilfe" if german else "Drive help"
    warning_label = "Unvollständige Inhalte" if german else "Incomplete content"
    close_label = "Schließen" if german else "Close"
    warning_button = ""
    warning_dialog = ""
    if issues:
        unique_issues = sorted(set(issues))
        items = "".join(f"<li>{html.escape(issue)}</li>" for issue in unique_issues)
        warning_title = f"{warning_label}: {len(unique_issues)}"
        warning_button = (
            f'<button type="button" class="warning-button" id="warnings-button" '
            f'aria-label="{warning_title}" title="{warning_title}" aria-haspopup="dialog" '
            'aria-controls="warnings-dialog"><svg viewBox="0 0 24 24" aria-hidden="true">'
            '<path d="M12 2 1 21h22L12 2z" fill="#f3b61f" stroke="#573e00" '
            'stroke-width="1.5" stroke-linejoin="round"/>'
            '<path d="M12 8v6m0 3v.2" fill="none" stroke="#332400" '
            'stroke-width="2" stroke-linecap="round"/></svg></button>'
        )
        warning_dialog = (
            f'<dialog id="warnings-dialog" aria-labelledby="warnings-title">'
            f'<h2 id="warnings-title">{warning_title}</h2><ul>{items}</ul>'
            f'<form method="dialog"><button type="submit">{close_label}</button></form></dialog>'
        )
    language = html.escape((lang or "EN").lower(), quote=True)
    help_version = html.escape(version, quote=True)
    return (
        f'<!doctype html><html lang="{language}" data-help-version="{help_version}"'
        f' data-bilingual="{str(lang is None).lower()}"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>'
        '<style>html,body{height:100%;margin:0}body{display:flex;flex-direction:column;'
        'font:16px sans-serif}nav{display:flex;align-items:end;flex-wrap:wrap;padding:.5rem .5rem 0;'
        'background:#f4f1ea;border-bottom:1px solid #aaa}button{font:inherit;padding:.45rem;cursor:pointer}'
        'nav button[data-page]{border:1px solid #aaa;border-bottom:0;border-radius:.35rem .35rem 0 0;'
        'background:#e2ded6;padding:.6rem .9rem;margin-right:.2rem;color:#333}'
        'nav button[data-page]:hover{background:#d4d0c8}'
        'nav button[data-page][aria-current="page"]{background:#fff;color:#111;'
        'box-shadow:inset 0 3px #a34820;font-weight:bold}'
        'nav button[data-page]:focus-visible{outline:2px solid #1261a0;outline-offset:-3px}'
        '.nav-spacer{margin-left:auto;display:flex;align-items:center;gap:.4rem}'
        '.warning-button{padding:.25rem;border:0;background:transparent;line-height:0}'
        '.warning-button svg{width:28px;height:28px}dialog{max-width:min(90vw,800px);max-height:80vh}'
        'dialog::backdrop{background:rgba(0,0,0,.4)}dialog li{overflow-wrap:anywhere}'
        '#context-menu{position:fixed;z-index:10;background:white;border:1px solid #888;'
        'box-shadow:0 4px 12px #0004;padding:.25rem}#context-menu button{display:block;width:100%;'
        'text-align:left;background:white;border:0}#context-menu button:hover,'
        '#context-menu button:focus{background:#e2ded6}'
        '#error{color:#a00;white-space:pre-wrap}iframe{border:0;width:100%;flex:1;min-height:0}</style>'
        f'</head><body><nav><button data-i18n="parameters" data-page="acopos_parameters.html">{parameters}</button>'
        f'<button data-i18n="errors" data-page="acopos_errors.html">{errors}</button>'
        f'<button data-i18n="constants" data-page="nc_constants.html">{constants}</button>'
        f'<button data-i18n="help" data-page="acopos_help/ncsoftware/acp10_drivefunctions/acopos_index.html">{help_label}</button>'
        f'<span class="nav-spacer">{warning_button}<button id="language" type="button" aria-label="Switch language">DE/EN</button></span>'
        f'</nav>{warning_dialog}<div id="error" role="alert"></div><iframe id="viewer" title="ACOPOS"></iframe>'
        '<div id="context-menu" role="menu" hidden><button type="button" role="menuitem" id="copy-original"></button>'
        '<button type="button" role="menuitem" id="open-original"></button></div>'
        f'<script id="archive" type="application/json">{archive}</script>'
        f'<script>{viewer_script}</script></body></html>'
    )
