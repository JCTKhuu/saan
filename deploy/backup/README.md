# Backup plan (restic)

Back up two things: a Postgres dump and the blob store.

1. Dump the database to a staging dir:
   `docker compose exec -T postgres pg_dump -U saan -Fc saan > /srv/saan-backup/db.dump`
2. Copy the blobs volume (content-addressed, so incremental backups dedupe well):
   `docker run --rm -v saan_blobs:/data/blobs:ro -v /srv/saan-backup:/out alpine tar -C /data -cf /out/blobs.tar blobs`
   or point restic directly at the volume's mountpoint.
3. Back up with restic:
   `restic -r <repo> backup /srv/saan-backup`
4. Schedule nightly (cron/systemd timer) and prune:
   `restic forget --keep-daily 7 --keep-weekly 4 --keep-monthly 6 --prune`
5. Test a restore periodically: `pg_restore -d saan db.dump` plus extract blobs.

Restore the DB and blobs together; blob rows reference digests.
