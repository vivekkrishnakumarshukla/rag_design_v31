# Enterprise RAG Playwright Framework v31 Design

## Goal
Build on v28+ behavior without breaking existing rules:
- `pageObjects/` = locators only
- `pages/` = methods only
- tests call page methods only
- strict reuse of finalized locators and methods
- JavaScript default, TypeScript optional by config
- no cross-file leakage
- no extra locators/methods in existing files unless explicitly allowed
- preserve testcase step order exactly

## Why v31 exists
Pure autonomous DOM crawl has two weaknesses:
1. It discovers many elements but often chooses the wrong intended one.
2. It can miss deep, business-specific flows that only appear when a human explores the app in the right sequence.

Playwright's codegen is strongest when a real interaction happens on the page. So v31 adds a **guided capture mode** where the user explores the app manually while the framework harvests exact locator evidence and stores it page by page.

## New commands

### 1) `start-guided-capture`
Starts a headed Playwright browser and opens the application for a manual walkthrough.

What happens:
- loads `.env` settings
- optionally bootstraps login/auth state
- opens the browser in headed mode
- injects a small recorder script into the page
- records user interactions like click, fill, select, navigation
- writes raw capture events to `workspace/capture/session.jsonl`

### 2) `save-captured-locators`
Reads the raw capture session and turns each captured event into validated locator candidates.

What happens:
- groups captured events by page
- derives CSS and XPath from the exact captured DOM node
- validates uniqueness on the page
- stores canonical capture catalog in `workspace/capture/catalog.json`

### 3) `materialize-pageobjects`
Reads the capture catalog and writes locators into the correct `pageObjects/<Page>.js|ts` files.

What happens:
- respects strict file ownership
- fills only explicitly listed locator prompts in existing files
- does not add extra locators to owned files
- reuses existing locators when they already match
- writes plain selector strings only

### 4) `generate-tests-from-catalog`
Generates tests from functional testcase steps using the stored catalog first, then existing page methods, then only allowed completions.

What happens:
- parses functional steps in strict order
- maps steps to existing page methods
- if an existing method skeleton matches, completes only that method
- methods call only locators from `pageObjects`
- test file calls only page methods
- validates the staged spec headlessly
- applies incremental autofix loop
- promotes only passing scripts to `output/generated/tests`

## Existing commands that remain
- `index-framework`
- `scan-dom`
- `prepare-framework`
- `generate-tests`
- `bootstrap-auth`
- `validate-generated`
- `self-heal`

v31 does not remove these. It adds a more reliable capture-first path for locator quality.

---

# Recommended end-to-end usage

## A. First-time setup
1. Configure `.env`
2. Prepare the existing framework files under:
   - `pageObjects/`
   - `pages/`
   - `tests/`
3. Add your prompt comments in the exact owned files

## B. Build framework knowledge
Run:
```bash
python -m enterprise_rag_playwright.cli index-framework --framework-dir examples/sample_framework --workspace workspace
```

## C. Capture exact locators by exploring manually
Run:
```bash
python -m enterprise_rag_playwright.cli start-guided-capture --base-url http://10.7.1.8 --framework-dir examples/sample_framework --workspace workspace
```
Then the user manually explores:
- dashboard
- submission page
- new submission page
- review page
- any deeper pages

The framework records exact clicked/filled elements while the user works.

## D. Convert captured events into a locator catalog
Run:
```bash
python -m enterprise_rag_playwright.cli save-captured-locators --framework-dir examples/sample_framework --workspace workspace
```

## E. Write locators into owned `pageObjects` files
Run:
```bash
python -m enterprise_rag_playwright.cli materialize-pageobjects --framework-dir examples/sample_framework --workspace workspace --output-dir output/generated
```

## F. Complete methods and generate tests from the catalog
Run:
```bash
python -m enterprise_rag_playwright.cli prepare-framework --framework-dir examples/sample_framework --workspace workspace --output-dir output/generated
python -m enterprise_rag_playwright.cli generate-tests-from-catalog --framework-dir examples/sample_framework --testcase-file examples/functional_testcases/login_and_new_button.md --workspace workspace --output-dir output/generated
```

## G. Run only the passing generated tests
From framework root:
```bash
cd examples/sample_framework
npx playwright test tests/login_and_new_button.spec.js
```

---

# High-level architecture in plain language

Think of the system as six teams:

1. **Settings team**
   Reads config and decides:
   - JS or TS
   - auth or no auth
   - provider selection

2. **Library team**
   Reads your current framework and creates a searchable memory.

3. **Explorer team**
   Opens the app and records what pages and elements really exist.
   In v31 this happens in two ways:
   - automatic crawl
   - guided manual capture

4. **Catalog team**
   Turns real captured elements into exact selectors and stores them in the right pageObject files.

5. **Page writer team**
   Completes page methods in the right `pages/<Page>.js|ts` file.

6. **Test writer + repair team**
   Writes tests in order, runs them, fixes them in rounds, and only keeps passing tests.

---

# Folder structure

## Framework side
```text
examples/sample_framework/
├── pageObjects/
│   ├── Dashboard.js
│   ├── SubmissionWizard.js
│   └── ReviewPage.js
├── pages/
│   ├── Dashboard.js
│   ├── SubmissionWizard.js
│   └── ReviewPage.js
├── testFixtures/
│   └── base.fixture.js
├── tests/
│   └── generated and validated specs
├── playwright.config.js
└── package.json
```

## RAG workspace side
```text
workspace/
├── index/
│   ├── chunks.json
│   ├── embeddings.npy
│   └── manifest.json
├── dom/
│   ├── dom_inventory.json
│   ├── locator_report.json
│   └── agent_capture_report.json
├── capture/
│   ├── session.jsonl
│   ├── catalog.json
│   └── catalog_by_page.json
└── runs/
```

## Output side
```text
output/generated/
├── tests/
├── failed_tests/
├── traceability.json
├── coverage.json
└── playwright_validation_report.json
```

---

# File-by-file design

## `src/enterprise_rag_playwright/cli.py`
This is the front door. Every command starts here.

### Responsibilities
- parse command line options
- load settings
- call the correct backend function

### New command handlers
- `start_guided_capture_cli(...)`
- `save_captured_locators_cli(...)`
- `materialize_pageobjects_cli(...)`
- `generate_tests_from_catalog_cli(...)`

---

## `src/enterprise_rag_playwright/config.py`
This file reads `.env` and stores all settings in one place.

### New settings in v31
- `GUIDED_CAPTURE_ENABLED`
- `GUIDED_CAPTURE_HEADED`
- `CAPTURE_OUTPUT_PATH`
- `CATALOG_OUTPUT_PATH`
- `CAPTURE_HOVER_HARVEST`
- `CAPTURE_VALIDATE_LOCATORS`
- `CAPTURE_PREFER_XPATH`
- `CAPTURE_PREFER_CSS`

### Plain meaning
This file answers questions like:
- Are we using JavaScript or TypeScript?
- Is the app authenticated?
- Where should we save the capture session?
- Should we prefer XPath or CSS in the catalog?

---

## `src/enterprise_rag_playwright/models/domain.py`
This file defines the common data shapes used across the project.

### Existing examples
- code chunk
- DOM element
- locator definition
- page method
- framework manifest

### New v31 models
- `CaptureEvent`
  - one user action recorded during guided capture
- `CapturedLocator`
  - exact locator data for one element
- `LocatorCatalogEntry`
  - normalized locator entry for pageObject materialization

### Plain meaning
This file defines what a “recorded click” or a “saved locator” looks like in a consistent format.

---

## `src/enterprise_rag_playwright/utils/files.py`
Simple file helpers.

### Responsibilities
- read text
- write text
- append text
- create folders
- iterate files

---

## `src/enterprise_rag_playwright/utils/json_utils.py`
Safely load and save JSON.

### Responsibilities
- parse model outputs
- parse saved reports and capture catalog files

---

## `src/enterprise_rag_playwright/utils/tokens.py`
Used when text is sent to the LLM.

### Responsibilities
- estimate token count
- truncate long text safely

---

## `src/enterprise_rag_playwright/providers/base.py`
Abstract contract for AI providers.

### Responsibilities
- text completion
- JSON completion
- embeddings

---

## `src/enterprise_rag_playwright/providers/responses_provider.py`
Real provider implementation.

### Responsibilities
- connect to OpenAI
- connect to Azure OpenAI
- send prompts
- generate embeddings

### Plain meaning
This file is the “AI cable” between your repo and the model.

---

## `src/enterprise_rag_playwright/providers/factory.py`
Chooses which provider implementation to create.

---

# RAG memory layer

## `src/enterprise_rag_playwright/indexing/scanner.py`
Finds files in the framework and classifies them.

### Responsibilities
- identify pageObject files
- identify page files
- identify tests, fixtures, utilities

---

## `src/enterprise_rag_playwright/indexing/chunker.py`
Splits framework code into smaller pieces.

### Why this exists
LLMs and embeddings work better on small relevant pieces than on whole big files.

### Responsibilities
- split by classes, functions, windows
- keep chunk metadata

---

## `src/enterprise_rag_playwright/indexing/embeddings.py`
Converts chunks into vectors.

### Plain meaning
Turns code into numbers so the system can search similar code later.

---

## `src/enterprise_rag_playwright/indexing/vector_store.py`
Stores and searches vectors.

### Responsibilities
- save embeddings
- load embeddings
- search similar chunks for a step or prompt

---

# Framework understanding layer

## `src/enterprise_rag_playwright/framework/parser.py`
Reads existing `pageObjects` and `pages`.

### Responsibilities
- extract locator prompts and finalized locators
- extract method signatures and incomplete methods

### Critical v31 rule
This parser marks:
- finalized locators
- finalized methods
- incomplete prompt-owned placeholders

That ownership information is later used to avoid duplicates.

---

## `src/enterprise_rag_playwright/framework/analyzer.py`
Builds a full manifest of the framework.

### Responsibilities
- list all pages, pageObjects, methods, locators
- save/load the manifest

---

## `src/enterprise_rag_playwright/framework/reuse_resolver.py`
Decides whether an existing locator or method should be reused.

### v31 role
This file becomes stricter:
- finalized existing methods win first
- finalized existing locators win first
- prompt-owned missing items can be completed
- no cross-file reuse that breaks ownership

---

## `src/enterprise_rag_playwright/framework/page_catalog.py`
Maps URLs/pages to framework file names.

### Responsibilities
- infer `Dashboard`, `SubmissionWizard`, `ReviewPage`, etc.
- handle route templates like `/44`, `/45` -> `/:id`

---

## `src/enterprise_rag_playwright/framework/language.py`
Chooses JS or TS extensions and import style.

---

## `src/enterprise_rag_playwright/framework/bootstrap.py`
Creates a starter framework when needed.

### Responsibilities
- create pageObjects
- create pages
- create fixtures
- create config files

---

## `src/enterprise_rag_playwright/framework/patcher.py`
Writes code into existing framework files.

### Responsibilities
- update locator values in pageObjects
- complete existing methods in pages
- ensure imports
- avoid locator hardcoding in page methods

### v31 rule
This file must never add more owned items than the file explicitly requested.

---

# DOM + guided capture layer

## `src/enterprise_rag_playwright/dom/inventory.py`
Normal DOM scanning.

### Responsibilities
- inspect page DOM
- collect elements, outerHTML, href, id, name, data-test
- collect CSS/XPath candidates

---

## `src/enterprise_rag_playwright/dom/locator_ranker.py`
Turns raw DOM into candidate selectors.

### v31 role
Still useful for automated crawl, but guided capture becomes more trusted than pure ranker guesses.

---

## `src/enterprise_rag_playwright/dom/resolver.py`
Matches testcase steps to DOM candidates.

### v31 role
Uses catalog-first matching:
1. captured catalog
2. finalized existing locators
3. live DOM fallback

---

## `src/enterprise_rag_playwright/dom/crawler.py`
Automatic breadth crawl.

### Responsibilities
- same-origin traversal
- seed route support
- dynamic route grouping
- authenticated or unauthenticated crawl

---

## `src/enterprise_rag_playwright/dom/discovery.py`
Loads seed routes and click plans.

---

## `src/enterprise_rag_playwright/dom/agent.py`
Autonomous click-based explorer.

### Responsibilities
- click navigation-like controls
- find deeper pages
- record transitions

---

## NEW `src/enterprise_rag_playwright/dom/guided_capture.py`
Core v31 module.

### Responsibilities
- launch headed Playwright session
- attach event listeners for click/fill/select/navigation
- capture the exact DOM node the user interacted with
- save raw events

### Main functions
- `start_guided_capture(...)`
- `_inject_capture_script(page)`
- `_read_capture_events(page)`
- `_persist_capture_event(...)`

### Plain meaning
This file is the “assistant quietly taking notes while the user explores the app.”

---

## NEW `src/enterprise_rag_playwright/dom/capture_catalog.py`
Converts raw capture session into clean locator catalog.

### Responsibilities
- group events by page
- derive CSS and XPath from captured element
- validate uniqueness
- choose preferred final selector
- write `catalog.json`

### Main functions
- `save_captured_locators(...)`
- `_derive_xpath_from_node(...)`
- `_derive_css_from_node(...)`
- `_validate_selector(page, selector)`
- `_catalog_entry_from_event(...)`

---

## `src/enterprise_rag_playwright/dom/codegen.py`
Optional Playwright codegen launcher.

### v31 role
Useful for debugging or assisted capture, but guided capture is the main new path.

---

## `src/enterprise_rag_playwright/dom/codegen_merge.py`
Merges codegen output into framework if needed.

---

# Generation layer

## `src/enterprise_rag_playwright/generation/prompt_library.py`
Stores prompt text for LLM tasks.

### Responsibilities
- parse testcase steps
- repair syntax/runtime issues
- generate explanations or structured JSON

### v31 role
Prompt use is reduced for locator discovery because guided capture becomes the stronger source of truth.

---

## `src/enterprise_rag_playwright/generation/action_parser.py`
Parses `.md` functional steps.

### Critical rule
Preserve step order exactly.

---

## `src/enterprise_rag_playwright/generation/page_catalog_builder.py`
Materializes locator catalogs.

### v31 role
This module now supports two sources:
1. automated DOM scan
2. guided capture catalog

### Ownership rule
Only fill the exact prompt-owned locators in the owned file.

---

## NEW `src/enterprise_rag_playwright/generation/catalog_materializer.py`
Writes the guided capture catalog into `pageObjects`.

### Responsibilities
- respect file ownership
- map catalog entries to prompt comments in the same file
- exact-cardinality behavior

### Main functions
- `materialize_pageobjects_from_catalog(...)`
- `_match_prompt_to_catalog_entry(...)`
- `_write_exact_owned_locator(...)`

---

## `src/enterprise_rag_playwright/generation/page_object_scaffolder.py`
Ensures page/pageObject files are normalized.

---

## `src/enterprise_rag_playwright/generation/page_object_completer.py`
Completes existing method skeletons.

### v31 role
- only completes existing owned method signatures
- never hardcodes locators into page methods
- uses `_resolveByKey(...)` or equivalent to read from pageObjects

---

## `src/enterprise_rag_playwright/generation/framework_preparer.py`
Main framework preparation pipeline.

### Responsibilities
- load manifest
- apply catalog materialization
- complete method skeletons
- preserve ownership rules
- run self-heal

---

## `src/enterprise_rag_playwright/generation/test_generator.py`
Writes the final tests.

### Responsibilities
- parse steps
- map steps to methods in order
- only emit method calls that exist
- stage spec inside framework
- validate and repair in rounds
- promote passing spec

### v31 role
Catalog-first generation path.

---

## NEW `src/enterprise_rag_playwright/generation/catalog_test_generator.py`
Optional thin wrapper for `generate-tests-from-catalog`.

### Responsibilities
- ensure capture catalog exists
- ensure pageObjects are materialized
- then call normal test generation with catalog priority enabled

---

## `src/enterprise_rag_playwright/generation/traceability.py`
Writes step-to-code traceability report.

---

# Validation and repair layer

## `src/enterprise_rag_playwright/validation/self_heal.py`
Repairs basic syntax/import problems.

---

## `src/enterprise_rag_playwright/validation/failure_analyzer.py`
Classifies runtime failures.

### Responsibilities
- syntax
- fixture/import
- collection
- page binding
- locator not found
- timeout
- navigation
- auth
- assertion

---

## `src/enterprise_rag_playwright/validation/runtime_autofix.py`
Incremental repair orchestrator.

### Responsibilities
- fix imports first
- fix locators second
- fix page methods third
- fix spec last
- rerun after each repair round

---

## `src/enterprise_rag_playwright/validation/playwright_runner.py`
Runs Playwright headlessly and saves artifacts.

### Responsibilities
- run staged spec
- save traces/videos/screenshots to `test-results`
- return failures to the autofix loop

---

# Reporting layer

## `src/enterprise_rag_playwright/reporting/locator_report.py`
Reports DOM-discovered locators.

## NEW `src/enterprise_rag_playwright/reporting/capture_report.py`
Reports what the guided capture session harvested.

### Responsibilities
- list pages visited manually
- list captured elements per page
- show chosen CSS/XPath
- show validation status

## `src/enterprise_rag_playwright/reporting/coverage.py`
Summarizes reuse/coverage.

## `src/enterprise_rag_playwright/reporting/report_writer.py`
Writes JSON reports.

---

# End-to-end flow in very plain language

## Flow 1: Build framework memory
When you run `index-framework`:
1. CLI starts
2. settings load
3. framework files are scanned
4. files are split into chunks
5. chunks become embeddings
6. vectors are saved
7. framework manifest is saved

Result:
The system now knows what methods and locators already exist.

## Flow 2: Guided manual capture
When you run `start-guided-capture`:
1. CLI starts
2. settings load
3. auth state is prepared if needed
4. Playwright opens a browser in headed mode
5. user explores the app manually
6. each click/fill/select/navigation is recorded
7. events are saved to `workspace/capture/session.jsonl`

Result:
The system now knows exactly which element the user really interacted with.

## Flow 3: Save captured locators
When you run `save-captured-locators`:
1. raw capture events are loaded
2. each event is grouped by page
3. CSS and XPath are derived from the exact node
4. uniqueness is validated
5. a clean catalog is saved

Result:
You now have a trusted locator catalog.

## Flow 4: Materialize pageObjects
When you run `materialize-pageobjects`:
1. the catalog is loaded
2. the framework manifest is loaded
3. each existing pageObject file is checked
4. only the exact owned prompts in that file are filled
5. no extra locators are added
6. no cross-file movement is allowed

Result:
Each pageObject contains the correct owned locators.

## Flow 5: Prepare framework
When you run `prepare-framework`:
1. pageObjects are normalized
2. page files are normalized
3. method skeletons are completed
4. methods are wired to owned locators
5. self-heal checks imports/syntax

Result:
Your framework is ready for test generation.

## Flow 6: Generate tests from catalog
When you run `generate-tests-from-catalog`:
1. functional testcase markdown is parsed in exact order
2. the system checks existing methods first
3. if a matching owned skeleton exists, it is completed
4. test lines are written in the same order as the testcase
5. staged spec is validated
6. autofix runs in rounds if needed
7. passing spec is promoted to `output/generated/tests`
8. failing spec stays in `output/generated/failed_tests`

Result:
Only passing generated tests are promoted.

---

# Exact command examples

## No-auth app
```bash
python -m enterprise_rag_playwright.cli index-framework --framework-dir examples/sample_framework --workspace workspace
python -m enterprise_rag_playwright.cli start-guided-capture --base-url http://10.7.1.8 --framework-dir examples/sample_framework --workspace workspace
python -m enterprise_rag_playwright.cli save-captured-locators --framework-dir examples/sample_framework --workspace workspace
python -m enterprise_rag_playwright.cli materialize-pageobjects --framework-dir examples/sample_framework --workspace workspace --output-dir output/generated
python -m enterprise_rag_playwright.cli prepare-framework --framework-dir examples/sample_framework --workspace workspace --output-dir output/generated
python -m enterprise_rag_playwright.cli generate-tests-from-catalog --framework-dir examples/sample_framework --testcase-file examples/functional_testcases/myflow.md --workspace workspace --output-dir output/generated
```

## Auth app
```bash
python -m enterprise_rag_playwright.cli bootstrap-auth --base-url https://your-app.example.com
python -m enterprise_rag_playwright.cli start-guided-capture --base-url https://your-app.example.com --framework-dir examples/sample_framework --workspace workspace
python -m enterprise_rag_playwright.cli save-captured-locators --framework-dir examples/sample_framework --workspace workspace
python -m enterprise_rag_playwright.cli materialize-pageobjects --framework-dir examples/sample_framework --workspace workspace --output-dir output/generated
python -m enterprise_rag_playwright.cli prepare-framework --framework-dir examples/sample_framework --workspace workspace --output-dir output/generated
python -m enterprise_rag_playwright.cli generate-tests-from-catalog --framework-dir examples/sample_framework --testcase-file examples/functional_testcases/myflow.md --workspace workspace --output-dir output/generated
```

---

# How this helps a low-technical user

Instead of trusting the AI to guess the right button from the whole page, you:
1. open the app
2. click through it normally
3. let the system quietly record the exact things you clicked
4. save those into the right pageObject files
5. then generate tests using those trusted locators

So the AI is used mostly for:
- reusing old framework pieces
- filling method bodies from skeletons
- repairing scripts in rounds

It is no longer the only source of truth for raw locator discovery.

That is why this v31 design is much more reliable than a pure autonomous DOM crawl.
