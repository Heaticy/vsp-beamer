SHELL := /bin/bash

LATEXMK ?= latexmk
LATEXMK_FLAGS := -xelatex -interaction=nonstopmode -halt-on-error -file-line-error
TEXINPUTS_ENV := $(CURDIR)/themes//:$(CURDIR)//:
VERSION := $(strip $(shell cat VERSION))
PACKAGE ?= build/vsp-beamer-$(VERSION).tds.tar.gz

DOCUMENTS := $(shell find templates practice -type f -name '*.tex' -exec grep -l '\\documentclass' {} + | sort)
PDFS := $(patsubst %.tex,build/%.pdf,$(DOCUMENTS))
PROJECT_FILES := $(shell find templates practice themes shared-assets -type f ! -name '*.md')
cache_base = .beamer-cache/$(1)/$(notdir $(1))
LOGS := $(foreach stem,$(basename $(DOCUMENTS)),$(call cache_base,$(stem)).log)

.PHONY: all build audit check layout-check release-check release render list clean update-check package install status verify-install uninstall rollback upgrade

all: update-check build

.PHONY: sync-sources check-sources

sync-sources:
	@python3 scripts/sync-sources.py --write

check-sources:
	@python3 scripts/sync-sources.py


update-check:
	@./scripts/check-update.sh || true

build: $(PDFS)

list:
	@printf '%s\n' $(DOCUMENTS)

# Normalize absolute and relative recorder inputs to project-relative paths.
define read_inputs
awk -v root="$(CURDIR)/" '/^INPUT / {
	path = substr($$0, 7);
	if (index(path, root) == 1) path = substr(path, length(root) + 1);
	sub(/^\.\//, "", path);
	if (path !~ /^\/|[[:space:]]/ && !seen[path]++) print path;
}' "$(1)"
endef

# Only existing source-tree inputs count. A missing, empty or source-only
# recorder falls back to the full set until latexmk records dependencies.
fls_inputs = $(if $(wildcard $(1)),$(filter $(PROJECT_FILES),$(shell $(call read_inputs,$(1)))))
recorded_deps = $(filter-out $(1).tex,$(call fls_inputs,$(call cache_base,$(1)).fls))

.SECONDEXPANSION:
build/%.pdf: %.tex $$(or $$(call recorded_deps,$$*),$$(PROJECT_FILES)) | check-sources
	@mkdir -p ".beamer-cache/$*" "$(dir $@)"
	@echo "[xelatex] $<"
	@TEXINPUTS="$(TEXINPUTS_ENV)" $(LATEXMK) $(LATEXMK_FLAGS) \
		-outdir=".beamer-cache/$*" "$<"
	@cp "$(call cache_base,$*).pdf" "$@"
	@echo "  -> $@"

audit: build
	@./scripts/audit-pdf.sh $(PDFS)

release-check:
	@./scripts/check-release.sh

layout-check: build/templates/tutorial-red-shtu.pdf build/templates/tutorial-tech-dark.pdf build/templates/tutorial-tech-light.pdf
	@python3 scripts/check-layout.py

.PHONY: web-check browser-check cli-check
web-check: build/practice/Presentation-WebMotion/Presentation-WebMotion.pdf
	@python3 tests/web-check.py

browser-check: build/practice/Presentation-WebMotion/Presentation-WebMotion.pdf
	@python3 tests/browser-check.py

cli-check: check-sources
	@python3 tests/cli-check.py

check: release-check build layout-check web-check cli-check
	@set -euo pipefail; \
	pattern='Overfull|Missing character|LaTeX Error|LaTeX Font Warning|Package .* Warning|Class beamer Warning'; \
	status=0; \
	grep -HEn "$$pattern" $(LOGS) || status=$$?; \
	if [[ $$status -ne 1 ]]; then \
		echo 'VSP-Beamer check failed.' >&2; exit 1; \
	fi; \
	echo 'All VSP-Beamer documents compiled without overflow, missing glyphs, font warnings, or package warnings.'
	@./scripts/audit-pdf.sh $(PDFS)

release: check package

render: check-sources
	@if [[ -z "$(INPUT)" ]]; then \
		echo 'Usage: make render INPUT=path/to/slides.tex [OUTPUT=/tmp/slides.pdf]' >&2; exit 2; \
	fi
	@set -euo pipefail; \
	input="$(INPUT)"; \
	rel="$${input%.tex}"; \
	build_dir=".beamer-cache/$$rel"; \
	output="$(OUTPUT)"; \
	if [[ -z "$$output" ]]; then output="build/$$rel.pdf"; fi; \
	mkdir -p "$$build_dir" "$$(dirname "$$output")"; \
	TEXINPUTS="$(TEXINPUTS_ENV)" $(LATEXMK) $(LATEXMK_FLAGS) -outdir="$$build_dir" "$$input"; \
	cp "$$build_dir/$$(basename "$$rel").pdf" "$$output"; \
	echo "$$output"

package: release-check
	@./scripts/vsp-beamer package --output "$(PACKAGE)"

.PHONY: html
html: check-sources
	@test -n "$(INPUT)" || { echo 'Usage: make html INPUT=slides.tex|slides.pdf [OUTPUT=directory] [ZIP=slides.zip]' >&2; exit 2; }
	@./scripts/vsp-beamer html "$(INPUT)" $(if $(OUTPUT),--output "$(OUTPUT)") $(if $(ZIP),--zip "$(ZIP)") $(if $(LIGHT),--light "$(LIGHT)")

install:
	@./scripts/vsp-beamer install --from "$(CURDIR)"

status:
	@./scripts/vsp-beamer status

verify-install:
	@./scripts/vsp-beamer verify

uninstall:
	@./scripts/vsp-beamer uninstall

rollback:
	@./scripts/vsp-beamer rollback

upgrade:
	@set -euo pipefail; \
	git rev-parse --verify HEAD >/dev/null 2>&1 || { echo 'No Git commit exists yet; publish the initial commit before make upgrade can be used.' >&2; exit 2; }; \
	git remote get-url origin >/dev/null 2>&1 || { echo 'No origin remote is configured.' >&2; exit 2; }; \
	git diff --quiet && git diff --cached --quiet || { echo 'Refusing to upgrade a checkout with tracked changes.' >&2; exit 2; }; \
	git pull --ff-only

clean:
	rm -rf .beamer-cache build
