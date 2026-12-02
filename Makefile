.PHONY: all individual deploy deploy-code deploy-db sync restart
.NOTPARALLEL:

REMOTE_HOST ?= hrdag0
REMOTE_DIR  ?= /opt/ripadb
DB_NAME     ?= ripadb

# Server-side files that are not in git and must survive `rsync --delete`
RSYNC_EXCLUDES := --exclude=/.git --exclude=/.venv --exclude=/uv.lock \
                  --exclude=__pycache__

all: individual

individual:
	$(MAKE) -C $@

# Full deploy: code + database
deploy: sync deploy-db restart

# Code-only deploy (no database dump)
deploy-code: sync restart

# Mirror the committed HEAD (git-tracked files only) to the server, plus
# article HTML rendered from that same commit. Uncommitted changes are NOT
# deployed.
sync:
	@git diff --quiet HEAD -- || \
		echo "WARNING: uncommitted changes will not be deployed" >&2
	@echo "==> Syncing $$(git rev-parse --abbrev-ref HEAD)@$$(git rev-parse --short HEAD) to $(REMOTE_HOST):$(REMOTE_DIR)..."
	stage=$$(mktemp -d) && chmod 755 "$$stage" && trap 'rm -rf "$$stage"' EXIT && \
	git archive HEAD | tar -x -C "$$stage" && \
	git rev-parse HEAD > "$$stage/REVISION" && \
	(cd "$$stage/api" && uv run --project $(CURDIR) python -m src.build_articles) && \
	rsync -rlptz --delete $(RSYNC_EXCLUDES) $(RSYNC_FLAGS) \
		"$$stage"/ $(REMOTE_HOST):$(REMOTE_DIR)/

deploy-db:
	@echo "==> Streaming database to $(REMOTE_HOST)..."
	pg_dump -Fc $(DB_NAME) | ssh $(REMOTE_HOST) "pg_restore --clean --if-exists -d $(DB_NAME)"

# daemon-reload picks up changes to deploy/ripadb-api.service (symlinked
# into /etc/systemd/system)
restart:
	@echo "==> Restarting API on $(REMOTE_HOST)..."
	ssh $(REMOTE_HOST) "sudo systemctl daemon-reload && sudo systemctl restart ripadb-api"
	@echo "==> Deploy complete."
