# PostgreSQL Restore + Automatic Deletion Ledger Replay (SEC 06 / NFR 07)
param(
    [Parameter(Mandatory = $true)]
    [string]$SqlFile,
    [string]$LedgerFile = "d:\Thuan\voc-insight-engine\backups\deletion_ledger_latest.csv",
    [string]$ProjectDir = "d:\Thuan\voc-insight-engine"
)

$ErrorActionPreference = "Stop"
if (-not (Test-Path $SqlFile)) { throw "Backup file not found: $SqlFile" }

Write-Host "[RESTORE] Restoring $SqlFile into PostgreSQL..."
Get-Content -Raw -Encoding utf8 $SqlFile | docker compose --project-directory $ProjectDir exec -T db psql -U voc -d voc_insight | Out-Null

if (Test-Path $LedgerFile) {
    Write-Host "[RESTORE] Replaying protected deletion_ledger from $LedgerFile (SEC 06 / NFR 07)..."
    $rows = Import-Csv $LedgerFile
    foreach ($r in $rows) {
        $rid = $r.record_id -replace "'", "''"
        if ($rid) {
            docker compose --project-directory $ProjectDir exec -T db psql -U voc -d voc_insight -c "UPDATE items SET status='DELETED' WHERE record_id='$rid'; DELETE FROM item_embeddings WHERE record_id='$rid'; INSERT INTO deletion_ledger (record_id, deleted_by, reason, reapplied_on_restore) VALUES ('$rid', 'restore_replay', 'reapplied_on_restore', TRUE);" | Out-Null
        }
    }
    Write-Host "[RESTORE] Replayed $($rows.Count) deletion ledger entries before serving users."
} else {
    Write-Host "[RESTORE] Warning: No deletion ledger file found at $LedgerFile"
}
Write-Host "[RESTORE] Complete."
