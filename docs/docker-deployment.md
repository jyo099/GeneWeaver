
# GeneWeaver Docker Deployment

## Overview

GeneWeaver supports containerized local development
using Docker Compose.

The deployment includes:

- FastAPI application and research dashboard.
- Celery scientific processing worker.
- PostgreSQL persistent database.
- Authenticated Redis message broker.
- Alembic database migration service.

## Requirements

- Docker Desktop or Docker Engine.
- Docker Compose.
- Available CPU and memory resources.

GPU hardware is not required for the current deployment.

## Configuration

Create .env.compose using .env.compose.example
as the configuration template.

Generate unique hexadecimal passwords for PostgreSQL
and Redis.

Never commit the private .env.compose file.

## Validate Configuration

    docker compose --env-file .env.compose config --quiet

## Build Application

    docker compose --env-file .env.compose build api

## Start Services

    docker compose --env-file .env.compose up -d

## Service Status

    docker compose --env-file .env.compose ps -a

The migration service should exit successfully.

The API, worker, PostgreSQL and Redis services
should remain running.

## Dashboard

    http://127.0.0.1:8000/

## API Documentation

    http://127.0.0.1:8000/docs

## Application Logs

    docker compose --env-file .env.compose logs --tail=100 api

    docker compose --env-file .env.compose logs --tail=100 worker

## Persistent Storage

PostgreSQL and Redis use dedicated Compose volumes.

Existing standalone Docker containers and volumes
are not reused or deleted by this deployment.

Existing SQLite records are not automatically
migrated into PostgreSQL.

## Resource Management

The API uses one Uvicorn worker.

The Celery worker uses a single execution process.

Memory and CPU limits are configured per service.

GPU acceleration is disabled in the current deployment.

## Stop Services

    docker compose --env-file .env.compose stop

## Restart Services

    docker compose --env-file .env.compose start

## Remove Containers

    docker compose --env-file .env.compose down

Do not use the -v option unless intentional deletion
of persistent database and Redis volumes is required.

## Deployment Testing

Enable live deployment tests in PowerShell:

    $env:GW_RUN_DEPLOYMENT_TESTS = "1"

Run the smoke tests:

    pytest tests/integration/test_container_deployment.py -v

Disable live deployment tests afterward:

    Remove-Item Env:GW_RUN_DEPLOYMENT_TESTS

Live tests submit a sample alignment job and persist
its results in the deployed database.

## Security

- The application container runs as a non-root user.
- PostgreSQL and Redis are not exposed to host ports.
- Redis requires authentication.
- The dashboard is bound to the local host.
- Private environment files are excluded from Git.
- Container logs have configured rotation limits.

## Limitations

This deployment is intended for local research
and development.

It does not establish production security,
high availability, clinical validity, GPU execution,
or genome-wide CRISPR screening accuracy.

Dependency and image version locking, TLS,
authentication, backup automation and production
monitoring require additional development.
