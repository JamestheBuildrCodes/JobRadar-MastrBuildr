.PHONY: dev-services api worker beat web migrate test e2e
dev-services:  ## PostgreSQL + Redis only, for local development
	docker compose up -d db redis
migrate:
	cd backend && alembic upgrade head
api:
	cd backend && uvicorn app.main:app --reload --port 8000
worker:
	cd backend && celery -A app.workers.celery_app.celery worker -Q critical,default,scan,ai -c 2 --loglevel=INFO
beat:
	cd backend && celery -A app.workers.celery_app.celery beat --loglevel=INFO
web:
	cd frontend && npm run dev
test:
	cd backend && python -m pytest && cd ../frontend && npm test
e2e:           ## real API + worker + beat against your local Postgres/Redis
	cd backend && python scripts/e2e_worker.py
