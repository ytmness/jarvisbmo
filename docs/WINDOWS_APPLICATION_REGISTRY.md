# Application Registry

Config: `config/windows/apps/*.yaml`.

Registro inicial: `calculator`, `notepad`, `explorer`, `cursor`.

Cursor solo conoce `executable_id`. Nunca paths/comandos libres.

Denegados: powershell, cmd, terminal, regedit, taskmgr, installers, ssh, credential managers.

`launch_type ∈ {path, app_uri, shell_app}` resuelto por Jarvis.

Abrir una app **no** autoriza automatizar todos sus controles — eso vive en manifests (`config/windows/manifests/`).
