# TaskBoard (DevOps Assignment 3, application)

A small to-do web application: **Python Flask** + **MariaDB**, run with **Docker Compose** and
deployed by a **Jenkins** pipeline on AWS EC2. The Selenium tests live in a separate repository
(`a3-selenium-tests`).

## What the app does
- list tasks with their priority and status, and the total count
- add a task (title, description, priority), with server-side validation
- edit, mark done / undo, and delete a task
- search by title and filter by priority
- About page, a custom 404 page, and `/health` (checks the database)

Every task is stored in the MariaDB database (`tasks` table), so it survives reloads and restarts.

## Files
| File | Purpose |
|---|---|
| `app.py` | the Flask application and its database code |
| `templates/`, `static/` | the HTML pages and the stylesheet |
| `Dockerfile` | the web container (gunicorn on port 5000) |
| `docker-compose.yml` | two services: `web` (published on port 8090) and `db` (MariaDB 10.11, volume `db_data`) |
| `Jenkinsfile` | the pipeline: Checkout, Deploy, Fetch tests, Test (headless Chrome in Docker), email |

## The pipeline
1. **Trigger**: a push to this repository (GitHub webhook to `http://<EC2-IP>:8081/github-webhook/`).
2. **Checkout**: gets this code and reads the pusher's email from the newest commit (`git log -1 --pretty=format:%ae`).
3. **Deploy**: `docker compose up -d --build`, then waits for `/health`.
4. **Fetch tests**: clones the test repository.
5. **Test**: builds the test image and runs it on the app's Docker network (`a3_default`) against `http://web:5000`.
6. **Email**: sends the results (and `report.html`) to the email from step 2.

## Run it by hand
```bash
docker compose up -d --build        # http://<EC2-IP>:8090
docker compose -p a3 down           # take it down (data volume kept)
```

Pipeline test push
Pipeline test push

Pipeline test fuck you 
