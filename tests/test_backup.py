import sqlite3
from datetime import date

from app import backup
from app.db import connect


def make_db(path):
    conn = connect(path)
    conn.execute("INSERT INTO meta (key, value) VALUES ('check', 'kept')")
    conn.commit()
    return conn


def test_daily_backup_makes_one_complete_copy_a_day(tmp_path):
    db_path, backups = tmp_path / "data" / "money.db", tmp_path / "backups"
    live = make_db(db_path)  # left open, like the running app's connection

    made = backup.make_daily_backup(db_path, backups, date(2026, 10, 14))

    assert made == backups / "money-2026-10-14.db"
    assert backup.make_daily_backup(db_path, backups, date(2026, 10, 14)) is None
    assert [p.name for p in backups.iterdir()] == ["money-2026-10-14.db"]
    assert list(db_path.parent.glob("backup-in-progress*")) == []
    copy = sqlite3.connect(made)
    assert copy.execute("SELECT value FROM meta WHERE key = 'check'").fetchone()[0] == "kept"
    copy.close()
    live.close()


def test_daily_backup_keeps_the_newest_copies_and_each_months_first(tmp_path):
    db_path, backups = tmp_path / "data" / "money.db", tmp_path / "backups"
    make_db(db_path).close()
    backups.mkdir()
    (backups / "notes.txt").write_text("not a backup")

    # The app wasn't running on December 1, and the year turns meanwhile.
    for day in ("2026-11-29", "2026-11-30", "2026-12-02", "2026-12-03", "2026-12-31", "2027-01-01", "2027-01-02", "2027-01-03"):
        backup.make_daily_backup(db_path, backups, date.fromisoformat(day), keep=2)

    kept = ["2026-11-29", "2026-12-02", "2027-01-01", "2027-01-02", "2027-01-03"]
    assert sorted(p.name for p in backups.iterdir()) == [f"money-{day}.db" for day in kept] + ["notes.txt"]
    assert backup.backup_summary(backups) == {"latest": "2027-01-03", "count": 5}


def test_backup_summary_without_backups(tmp_path):
    assert backup.backup_summary(tmp_path / "missing") == {"latest": None, "count": 0}


def test_backups_go_on_with_automatic_syncing_off(settings, monkeypatch):
    from app import main, sync
    connect(settings.db_path).close()
    monkeypatch.setattr(sync, "run_sync", lambda *args: (_ for _ in ()).throw(AssertionError("synced")))
    assert settings.sync_interval_hours == 0
    main.background_work(settings)
    assert [p.name for p in settings.backup_dir.iterdir()] == ["money-2026-10-14.db"]  # today, as the tests fix it
