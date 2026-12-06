import procrastinate

from saan.config import get_settings

app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(
        conninfo=get_settings().psycopg_conninfo,
        kwargs={"connect_timeout": 3},
    ),
    import_paths=["saan.jobs.tasks"],
)
