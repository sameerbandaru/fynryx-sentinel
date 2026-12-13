# Backup and Restore

## Backup

```bash
DATABASE_URL=postgresql://... infrastructure/backup/backup.sh /secure/path/sentinel.dump
```

## Restore

```bash
DATABASE_URL=postgresql://... infrastructure/backup/restore.sh /secure/path/sentinel.dump
```

## Rules

- Backups are written outside the repository.
- Restore targets a scratch database first; never overwrite production without authorization.
- Test restore row counts before promotion.
- Never commit dumps or credentials.
