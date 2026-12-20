## Resumen

<!-- Qué cambia y por qué. -->

## Alcance y riesgos

<!-- ¿Afecta a alcance, autorizaciones HITL, integridad de evidencia, esquema SQLite o secretos? -->

## Verificación

<!-- Comandos ejecutados y resultado. -->

- [ ] `./scripts/quality.sh --require-lint` pasa en local (tests, cobertura ≥75 %, secretos, bridge, ruff, black, mypy)
- [ ] No hay credenciales, tokens ni datos reales de clientes en el diff, tests o documentación
- [ ] Cambios de BD son aditivos, migrables e idempotentes (`migrate_db.py`)
- [ ] Documentación afectada actualizada (`docs/`, `README.md`, `CHANGELOG.md`)
- [ ] Se mantienen las garantías HITL, de alcance y de integridad de evidencia
