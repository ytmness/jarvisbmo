# Project Registry

Projects live in `config/projects/*.yaml`.

Cursor only sees `project_id` (`repo_id` in `graphify.query`).

First project: `jarvis` with `repo_root_env: JARVIS_PROJECT_JARVIS_ROOT` (fallback `.`).

Arbitrary filesystem paths from Cursor are rejected (`PATH_ESCAPE` / `PROJECT_NOT_REGISTERED`).
