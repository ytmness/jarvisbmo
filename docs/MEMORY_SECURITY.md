# Memory Security

- Path confinement (`is_relative_to`, no `..`, symlink/junction, ADS, UNC)
- Secret scanner forces `restricted`
- Atomic writes + hash TOCTOU
- Managed blocks protect manual content
- Memory content treated as untrusted data for the model
- No note bodies in operational SQLite audit
