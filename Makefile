.DEFAULT_GOAL := help

# At least minimum_prek_version in prek.toml.
PREK_VERSION := 0.6.0

PIN_ACTION_IMAGE := mheap/pin-github-action:3.5.2@sha256:ba17de75e22e81510b0ac11a712a60c76ec45892abaef2fa9094b5ebeb01bed0

.PHONY: help lint install-dev update-actions container-lint container-shell container-run docs docs-serve

help:
	@echo "Available targets:"
	@echo "  lint            - Run all prek hooks across the whole repository"
	@echo "  install-dev     - Install local dev tooling and register git hooks"
	@echo "  update-actions  - Update pinned actions in GitHub workflows and the cm-lab action"
	@echo "  container-lint  - Run all prek hooks in the Linux dev container (as CI does)"
	@echo "  container-shell - Start a shell in the Linux dev container"
	@echo "  container-run   - Run CMD in the Linux dev container, e.g. make container-run CMD='prek run --files a.yml'"
	@echo "  docs            - Build the documentation site into site/, as CI does"
	@echo "  docs-serve      - Preview the documentation site on http://localhost:8000"
	@echo "  help            - Show this help message"

lint:
	@command -v prek > /dev/null || { echo "Error: 'prek' not found. Run 'make install-dev' first."; exit 1; }
	@prek run --all-files

install-dev:
	@prek validate-config prek.toml > /dev/null 2>&1 \
		|| uv tool install --force 'prek==$(PREK_VERSION)' 2> /dev/null \
		|| pipx install --force 'prek==$(PREK_VERSION)' 2> /dev/null \
		|| pip install 'prek==$(PREK_VERSION)' \
		|| { echo "Error: cannot install prek $(PREK_VERSION). Install uv or pipx, or activate a virtual environment, and run this again."; exit 1; }
	@PATH="$$HOME/.local/bin:$$PATH" prek install

update-actions:
	@echo "Updating pinned actions in GitHub workflows and the cm-lab action..."
	@docker run --rm -v "$(CURDIR):/workflows" $(PIN_ACTION_IMAGE) .github/workflows/ .github/actions/cm-lab/action.yml

# Keep $ in CMD for the shell: make expands an exported variable.
override CMD := $(value CMD)
export CMD

container-lint:
	@.devcontainer/run.sh prek run --all-files

container-shell:
	@.devcontainer/run.sh

container-run:
	@test -n "$$CMD" || { echo "Error: set CMD, e.g. make container-run CMD='prek run --files a.yml'"; exit 1; }
	@.devcontainer/run.sh sh -c "$$CMD"

# The documentation site. Install tools/docs/requirements.txt (in a virtual
# environment) and pngquant first: docs/development/docs.md.
docs:
	@python3 tools/docs/build.py build --strict --offline-zip

docs-serve:
	@python3 tools/docs/build.py serve
