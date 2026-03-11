.PHONY: up down logs backend-shell migrate superuser seed-demo seed-demo-with-pricing pricing-train test frontend-install frontend-build monitoring-up monitoring-down metrics-curl loadtest-ui loadtest-headless-smoke

up:
	docker compose up --build

down:
	docker compose down -v

logs:
	docker compose logs -f --tail=200

backend-shell:
	docker compose exec backend bash

migrate:
	docker compose exec backend python manage.py migrate

superuser:
	docker compose exec backend python manage.py createsuperuser

seed-demo:
	docker compose exec backend python manage.py seed_demo_data --days 15

seed-demo-with-pricing:
	docker compose exec backend python manage.py seed_demo_data --days 15 --train-pricing-model

pricing-train:
	docker compose exec backend python manage.py train_pricing_model --days-ahead 45 --samples-per-instance 24 --activate --include-order-history --ensure-future-instances

test:
	docker compose exec backend python manage.py test

frontend-install:
	cd frontend && npm install

frontend-build:
	cd frontend && npm run build

monitoring-up:
	docker compose up -d prometheus grafana

monitoring-down:
	docker compose stop prometheus grafana locust

metrics-curl:
	curl -s http://localhost:8000/metrics | head -n 40

loadtest-ui:
	docker compose up -d locust

loadtest-headless-smoke:
	docker compose run --rm -e LOCUST_MODE=headless -e LOCUST_USERS=10 -e LOCUST_SPAWN_RATE=2 -e LOCUST_RUN_TIME=2m locust \
		-f /mnt/locust/locustfile.py --headless --users 10 --spawn-rate 2 --run-time 2m --host http://backend:8000 --only-summary
