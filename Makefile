# Jelajah — Makefile (Docker Compose)
#
# Dev stack (docker-compose.yml):
#   backend      Django REST API        http://localhost:8000
#   frontend     React SPA (v1, prod)   http://localhost:5173
#   frontend-v2  React SPA (v2, WIP)    http://localhost:5174
#   db           PostgreSQL             localhost:5433 (container port 5432)
#
# Prod stack (docker-compose.prod.yml):
#   backend      Django REST API
#   frontend-v2  React SPA (v2)
#   db           PostgreSQL
#   Used by Coolify for production deployment
#
# Quick start:
#   make up        # build (if needed) and start all services in the background
#   make logs      # follow logs from all services
#   make down      # stop and remove all containers

SHELL   := /bin/bash
COMPOSE := docker compose
COMPOSE_PROD := docker compose -f docker-compose.prod.yml

.DEFAULT_GOAL := help

.PHONY: help
help: ## Show this help
	@grep -E '^[a-zA-Z0-9_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------------------
# Lifecycle
# ---------------------------------------------------------------------------

.PHONY: build
build: ## Build (or rebuild) all dev images
	$(COMPOSE) build

.PHONY: build-prod
build-prod: ## Build (or rebuild) all prod images
	$(COMPOSE_PROD) build

.PHONY: up
up: ## Build if needed and start all dev services in the background
	$(COMPOSE) up --build -d

.PHONY: up-prod
up-prod: ## Build if needed and start all prod services in the background
	$(COMPOSE_PROD) up --build -d

.PHONY: run
run: ## Build if needed and start all dev services in the foreground (Ctrl-C stops)
	$(COMPOSE) up --build

.PHONY: run-prod
run-prod: ## Build if needed and start all prod services in the foreground (Ctrl-C stops)
	$(COMPOSE_PROD) up --build

.PHONY: down
down: ## Stop and remove all dev containers
	$(COMPOSE) down

.PHONY: down-prod
down-prod: ## Stop and remove all prod containers
	$(COMPOSE_PROD) down

.PHONY: restart
restart: ## Restart all dev services
	$(COMPOSE) restart

.PHONY: restart-prod
restart-prod: ## Restart all prod services
	$(COMPOSE_PROD) restart

.PHONY: ps
ps: ## Show running dev services
	$(COMPOSE) ps

.PHONY: ps-prod
ps-prod: ## Show running prod services
	$(COMPOSE_PROD) ps

.PHONY: logs
logs: ## Follow logs from all dev services
	$(COMPOSE) logs -f

.PHONY: logs-prod
logs-prod: ## Follow logs from all prod services
	$(COMPOSE_PROD) logs -f

# ---------------------------------------------------------------------------
# Per-service (usage: make up-one s=frontend-v2, make sh s=backend)
# ---------------------------------------------------------------------------

.PHONY: up-one
up-one: ## Start a single service: make up-one s=<service>
	$(COMPOSE) up --build -d $(s)

.PHONY: sh
sh: ## Open a shell in a service: make sh s=<service>
	$(COMPOSE) exec $(s) sh

# ---------------------------------------------------------------------------
# Backend helpers (run inside the backend container)
# ---------------------------------------------------------------------------

.PHONY: migrate
migrate: ## Apply Django migrations
	$(COMPOSE) exec backend python manage.py migrate

.PHONY: makemigrations
makemigrations: ## Create Django migrations
	$(COMPOSE) exec backend python manage.py makemigrations

.PHONY: superuser
superuser: ## Create a Django superuser
	$(COMPOSE) exec backend python manage.py createsuperuser

.PHONY: test
test: ## Run backend tests
	$(COMPOSE) exec backend python manage.py test

# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------

.PHONY: clean
clean: ## Stop containers and remove volumes (drops the DB + node_modules)
	$(COMPOSE) down -v
