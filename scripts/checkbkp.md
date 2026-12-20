# Verificar integridad del respaldo
sha256sum -c backups/redteam_backup_YYYYMMDD_HHMMSS.tar.gz.gpg.sha256

# Descifrar y extraer (GPG)
gpg -d backups/redteam_backup_YYYYMMDD_HHMMSS.tar.gz.gpg | tar -xzf -

# Descifrar y extraer (Age con passphrase)
age -d backups/redteam_backup_YYYYMMDD_HHMMSS.tar.gz.age | tar -xzf -