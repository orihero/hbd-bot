# Bayram — Tabriklar, Qoʻshiqlar. Developer entry points.
# `make test`, `make lint` and `make typecheck` need no Docker, no keys and no network.
#
# THE GATES, AND WHICH ONE COVERS WHAT. `make check` is the Python half only — ruff, mypy
# and the coverage run. It deliberately does NOT run `make ui-check`, the console's own gates
# (tsc, eslint, vitest and the localization suite). Before a release, run both.
#
# THERE IS NO BROWSER GATE. The Playwright suite lived in `admin-ui/`, the legacy console
# removed on 2026-09-16, and it asserted on that console's own bundle and font pipeline — so
# it could not have been pointed at $(UI) without a rewrite, and `make ui-e2e` had already
# been unrunnable for some time (it called `npm run e2e` in $(UI), which declares no such
# script). What went with it is worth naming, because nothing replaced it: jsdom implements no
# CSP, so no remaining check can see a Content-Security-Policy regression in a real browser.
# The POLICY is still covered in Python by `tests/test_admin/test_security_headers.py` and
# `test_spa_nonce.py`; what is not covered is whether the built bundle actually complies with
# it. Restoring that means new specs against $(UI), not resurrecting the old ones.
#
# `ui-check` targets $(UI), the console that is actually deployed. Until 2026-09-10 it ran the
# legacy console's script list against admin-dashboard and therefore FAILED ON A GREEN TREE, at
# `tokens:check`, a script admin-dashboard does not define — and because that line came last the
# target also never reached admin-dashboard's `test:unit`, so its component suite was guarded by
# no target at all. Each package's gate runs that package's own scripts; there is now one package.

PYTHON  := .venv/bin/python
PIP     := uv pip install --python $(PYTHON)
SRC     := src/bayram
# Referenced by `lint` and `format`, and it must stay defined: an undefined TESTS expands to
# nothing, so `make lint` silently narrows to src/bayram and the gate stops covering the suite
# while still reporting success. mypy reads its own `files = ["src","tests"]` out of
# pyproject.toml and is unaffected, which is exactly what makes the gap quiet.
TESTS   := tests
UI      := admin-dashboard

# ENV — WHICH SET OF DOTENV FILES the long-running processes read. Not the same thing as
# BAYRAM_ENVIRONMENT, which is what the code branches on (fake providers refused, DEBUG refused,
# a public origin required). This picks the FILE; that file says which environment it is.
#
#   make dev                 .env          + .env.admin      + .env.payme   (the default)
#   make admin ENV=prod      .env.prod     + .env.admin.prod + .env.payme.prod
#
# THREE variables and not one derived path, and that is deliberate rather than repetitive:
# each process reads a different file BECAUSE each holds a different set of credentials — the
# bot holds four outbound vendor keys, the panel holds none, and the gateway holds one inbound
# verification secret. One knob deriving all three would be one edit away from pointing them at
# the same file, which is the mistake the separate processes exist to make impossible.
#
# `dev` maps to the bare names deliberately: a checkout that has only ever had `.env` keeps
# working with no rename and no flag, and `git status` on this branch stays quiet.
#
# On the VPS none of this is used. systemd sets BAYRAM_ENV_FILE=/etc/bayram/bot.env directly, so
# the secrets live outside the checkout and a stray `.env` left in /srv/bayram cannot be read
# by accident. See deploy/README.md.
ENV ?= dev
ifeq ($(ENV),dev)
ENV_FILES :=
else
ENV_FILES := BAYRAM_ENV_FILE=.env.$(ENV) BAYRAM_ADMIN_ENV_FILE=.env.admin.$(ENV) BAYRAM_PAYME_ENV_FILE=.env.payme.$(ENV) BAYRAM_WEBAPI_ENV_FILE=.env.webapi.$(ENV)
endif

.DEFAULT_GOAL := help
.PHONY: help install up down dev worker admin admin-bootstrap payme webapi demo test test-all cov cov-admin lint format typecheck check migrate revision clean ui-install ui ui-build ui-check webapp webapp-build webapp-check i18n-export

# `0-9` stays in the target-name class even though no current target has a digit: it cost
# nothing and the omission has already bitten once, when `ui-e2e` and `ui-e2e-install` were
# invisible here — the two targets nobody was obliged to run were also the two `make help`
# never mentioned.
help: ## Show this help
	@grep -hE '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: ## Create .venv and install the package with dev extras
	uv venv --python 3.12 .venv
	$(PIP) -e ".[dev]"

up: ## Start Postgres 16 + Redis 7
	docker compose up -d

down: ## Stop them, keeping data
	docker compose down

dev: ## Run the Telegram bot (long polling).  ENV=prod reads .env.prod
	$(ENV_FILES) $(PYTHON) -m bayram.main

worker: ## Run the ARQ worker.  ENV=prod reads .env.prod
	$(ENV_FILES) $(PYTHON) -m arq bayram.worker.WorkerSettings

admin: ## Run the admin API (loopback only; put a TLS proxy in front of it)
	$(ENV_FILES) $(PYTHON) -m uvicorn bayram.admin.app:app --host 127.0.0.1 --port 8080

admin-bootstrap: ## First OWNER, prompting for the password:  make admin-bootstrap u=owner
	@test -n "$(u)" || (echo 'usage: make admin-bootstrap u=<username> [args="--reset-owner"]' \
		&& echo '       the password is never an argument — you are prompted, or use' \
		&& echo '       args="--password-file /path" on a file only you can read' && exit 1)
	$(ENV_FILES) $(PYTHON) -m bayram.admin.bootstrap --username "$(u)" $(args)

# The fourth process. It reads .env.payme — NOT .env and NOT .env.admin — and it is off unless
# that file sets BAYRAM_PAYME_ENABLED=true, so this target is a boot refusal naming the variable
# on a checkout that has not configured it. Loopback only: Payme reaches it through a TLS
# terminator that enforces the caller allowlist, never directly. See docs/deployment/08-payme.md.
payme: ## Run the Payme Merchant API endpoint (loopback only; TLS terminator in front of it)
	$(ENV_FILES) $(PYTHON) -m uvicorn bayram.payme.app:app --host 127.0.0.1 --port 8091

# The fifth process: the web + Mini App API. It reads .env.webapi and nothing else, and it is
# off unless BAYRAM_WEBAPI_ENABLED=true there. See docs/deployment/13-webapi.md.
webapi: ## Run the web + Mini App API on :8092 (loopback only)
	$(ENV_FILES) $(PYTHON) -m uvicorn bayram.webapi.app:app --host 127.0.0.1 --port 8092

# Both SPAs are npm workspaces of the repository root with ONE lockfile (package-lock.json at
# the root; WEB_AND_MINI_APP_BUILD_PLAN §4.7), so the install runs there, once, for both.
ui-install: ## Install both SPAs' Node dependencies (npm workspaces root)
	npm install

ui: ## Run the modern admin dashboard dev server on :5174, proxying /api to the API on :8080
	@echo "Needs 'make admin' in another shell, and BAYRAM_ADMIN_PUBLIC_ORIGIN=http://localhost:5174"
	@echo "in .env.admin — the dev proxy forwards the browser's real Origin (changeOrigin: false),"
	@echo "so the API's origin check is live in development too. That is deliberate."
	cd $(UI) && npm run dev

ui-build: ## Build the modern admin dashboard into src/bayram/admin/static/
	cd $(UI) && npm run build

# FOUR SCRIPTS, AND NEITHER RUNNER SUBSUMES THE OTHER. admin-dashboard splits its suites:
# `test:unit` is vitest over `src/**/*.test.tsx` (the components), and `test` is the bespoke
# tsx harness in `tests/run-all.ts` that asserts 100% key parity and interpolation-token
# consistency across en/ru/uz. Running only one leaves the other guarded by nobody — which is
# exactly what this target used to do.
#
# `tokens:check` is NOT here, and that is now simply because no such script exists: the
# annotator (`tools/annotate-tokens.mts`) and the tokens.css it measured belonged to the legacy
# console, removed on 2026-09-16. admin-dashboard has never declared one. If the contrast
# contract is wanted back it has to be rebuilt against this package's stylesheet.
ui-check: ## The deployed console's gates: typecheck, lint, vitest and the localization suite
	cd $(UI) && npm run typecheck && npm run lint && npm run test:unit && npm test

# The web + Mini App SPA (webapp/). Its dev server proxies /api, /g and /m to `make webapi`.
webapp: ## Run the web SPA dev server on :5175, proxying the API to :8092
	npm run dev -w webapp

webapp-build: ## Build the web SPA into src/bayram/webapi/static/
	npm run build -w webapp

webapp-check: ## The web SPA's and shared packages' gates: typecheck, lint, vitest
	npm run typecheck -w webapp -w packages/api-core && npm run lint -w webapp -w packages/api-core && npm run test:unit -w webapp -w packages/api-core

i18n-export: ## Re-export the shared copy to webapp/src/i18n/generated/ (CI runs it with --check)
	$(PYTHON) -m bayram.i18n.export

demo: ## One full kit, offline: no keys, no Redis, no Postgres, no spend
	BAYRAM_USE_FAKE_PROVIDERS=1 $(PYTHON) -m bayram.demo

test: ## Unit tests only — no network, Redis, Postgres or ffmpeg
	$(PYTHON) -m pytest -m "not integration"

test-all: ## Every test, including those marked integration
	$(PYTHON) -m pytest

cov: ## Unit tests with the 80% coverage gate
	$(PYTHON) -m pytest -m "not integration" --cov --cov-report=term-missing

cov-admin: cov ## Re-report the same run against src/bayram/admin and the shared src/bayram/http, gated at 85%
	$(PYTHON) -m coverage report --include='src/bayram/admin/*,src/bayram/http/*' --fail-under=85

lint: ## ruff check
	$(PYTHON) -m ruff check $(SRC) $(TESTS)

format: ## ruff format + autofix
	$(PYTHON) -m ruff format $(SRC) $(TESTS)
	$(PYTHON) -m ruff check --fix $(SRC) $(TESTS)

typecheck: ## mypy --strict
	$(PYTHON) -m mypy

check: lint typecheck cov ## The Python gates. NOT ui-check — see the top of this file

migrate: ## Apply Alembic migrations.  ENV=prod reads .env.prod
	$(ENV_FILES) $(PYTHON) -m alembic -c migrations/alembic.ini upgrade head

revision: ## Autogenerate a migration:  make revision m="add orders"
	@test -n "$(m)" || (echo 'usage: make revision m="describe the change"' && exit 1)
	$(ENV_FILES) $(PYTHON) -m alembic -c migrations/alembic.ini revision --autogenerate -m "$(m)"

clean: ## Remove caches and build artefacts
	rm -rf .pytest_cache .mypy_cache .ruff_cache .coverage htmlcov build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
