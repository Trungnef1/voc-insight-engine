# Automated PostgreSQL Backup + Deletion Ledger Export + 35-Day Retention (SEC 06 / NFR 07)
param(
    [string]$ProjectDir = "d:\Thuan\voc-insight-engine",
    [string]$BackupDir = "d:\Thuan\voc-insight-engine\backups",
    [int]$RetentionDays = 35
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$ts = Get-Date -Format "yyyyMMdd_HHmmss"
$sqlFile = Join-Path $BackupDir "voc_insight_$ts.sql"
$ledgerFile = Join-Path $BackupDir "deletion_ledger_latest.csv"

Write-Host "[BACKUP] Dumping PostgreSQL database to $sqlFile ..."
docker compose --project-directory $ProjectDir exec -T db pg_dump -U voc -d voc_insight --clean --if-exists | Out-File -FilePath $sqlFile -Encoding utf8

Write-Host "[BACKUP] Exporting protected deletion_ledger to $ledgerFile (SEC 06 / NFR 07)..."
docker compose --project-directory $ProjectDir exec -T db psql -U voc -d voc_insight -c "\copy (SELECT record_id, deleted_by, reason, deleted_at FROM deletion_ledger ORDER BY id) TO STDOUT WITH CSV HEADER" | Out-File -FilePath $ledgerFile -Encoding utf8

# Enforce 35-day backup expiration (Annex C / SEC 06)
$cutoff = (Get-Date).AddDays(-$RetentionDays)
$expired = Get-ChildItem -Path $BackupDir -Filter "voc_insight_*.sql" | Where-Object { $_.LastWriteTime -lt $cutoff }
foreach ($f in $expired) {
    Remove-Item $f.FullName -Force
    Write-Host "[RETENTION] Removed expired backup (> $RetentionDays days): $($f.Name)"
}

Write-Host "[BACKUP] Done: $sqlFile ($((Get-Item $sqlFile).Length) bytes)"
