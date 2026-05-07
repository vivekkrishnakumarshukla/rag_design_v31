from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import orjson

from enterprise_rag_playwright.dom.capture_catalog import load_capture_catalog
from enterprise_rag_playwright.framework.analyzer import analyze_framework
from enterprise_rag_playwright.framework.patcher import ensure_locator_file, upsert_locator
from enterprise_rag_playwright.framework.parser import parse_locator_definitions


def _comment_prompts(locator_file: Path) -> list[str]:
    prompts: list[str] = []
    for line in locator_file.read_text(encoding='utf-8').splitlines():
        stripped = line.strip()
        if stripped.startswith('//'):
            prompts.append(stripped.lstrip('/').strip())
    return prompts


def _normalize(text: str) -> str:
    value = (text or '').strip()
    value = re.sub(r'<([^>]+)>', r'\1', value)
    value = re.sub(r'\b(locator|generate|store|for|the|of|button|input|textbox|field|text|label|link|dropdown|select|combobox)\b', ' ', value, flags=re.IGNORECASE)
    value = re.sub(r'\s+', ' ', value).strip().lower()
    return value


def _prompt_key(prompt: str) -> str:
    tokens = re.findall(r'[A-Za-z0-9]+', prompt)
    if not tokens:
        return 'generatedLocator'
    head, *tail = tokens[:6]
    base = head[:1].lower() + head[1:] + ''.join(t[:1].upper() + t[1:] for t in tail)
    low = prompt.lower()
    if 'button' in low:
        return base + 'Button'
    if 'dropdown' in low or 'select' in low or 'combobox' in low:
        return base + 'Select'
    if 'checkbox' in low:
        return base + 'Checkbox'
    if 'text' in low or 'label' in low:
        return base + 'Text'
    return base + 'Input'


def _page_hints(locator_file: Path) -> set[str]:
    hints = {locator_file.stem.lower().replace('page', '')}
    return {hint for hint in hints if hint}


def _match_event(prompt: str, events: list[dict[str, Any]], page_hints: set[str]) -> dict[str, Any] | None:
    wanted = _normalize(prompt)
    wanted_tokens = set(re.findall(r'[a-z0-9]+', wanted))
    best = None
    best_score = 0.0
    for event in events:
        hay = ' '.join([
            str(event.get('summary_text', '')),
            str((event.get('element') or {}).get('href', '')),
            str(event.get('url', '')),
            str(event.get('route_template', '')),
            str(event.get('title', '')),
        ]).lower()
        score = len(wanted_tokens & set(re.findall(r'[a-z0-9]+', hay)))
        if any(hint and hint in hay for hint in page_hints):
            score += 2.0
        if wanted and wanted in hay:
            score += 2.5
        if score > best_score:
            best = event
            best_score = score
    return best if best_score > 0 else None


def materialize_pageobjects_from_catalog(framework_dir: Path, catalog_path: Path, report_dir: Path | None = None) -> tuple[Path, list[dict[str, Any]]]:
    manifest = analyze_framework(framework_dir)
    catalog = load_capture_catalog(catalog_path)
    events = catalog.get('events', [])
    decisions: list[dict[str, Any]] = []
    for locator_file_path in manifest.page_object_files:
        locator_file = Path(locator_file_path)
        ensure_locator_file(locator_file)
        prompts = _comment_prompts(locator_file)
        page_hints = _page_hints(locator_file)
        existing = {loc.key: loc.value for loc in parse_locator_definitions(locator_file)}
        for prompt in prompts:
            key = _prompt_key(prompt)
            if key in existing:
                decisions.append({'locator_file': str(locator_file), 'prompt': prompt, 'locator_key': key, 'status': 'reused_existing'})
                continue
            matched = _match_event(prompt, events, page_hints)
            if not matched:
                decisions.append({'locator_file': str(locator_file), 'prompt': prompt, 'locator_key': key, 'status': 'unmatched_catalog'})
                continue
            selector = matched.get('selector_xpath') or matched.get('selector_css') or ''
            if not selector:
                decisions.append({'locator_file': str(locator_file), 'prompt': prompt, 'locator_key': key, 'status': 'matched_without_selector'})
                continue
            upsert_locator(locator_file, key, selector, comment=f"Captured from guided session: {prompt}")
            decisions.append({'locator_file': str(locator_file), 'prompt': prompt, 'locator_key': key, 'status': 'materialized_from_catalog', 'selector': selector, 'url': matched.get('url', '')})
    report_dir = report_dir or (framework_dir / 'catalog_reports')
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / 'catalog_materialization_report.json'
    report_path.write_bytes(orjson.dumps(decisions, option=orjson.OPT_INDENT_2))
    return report_path, decisions
