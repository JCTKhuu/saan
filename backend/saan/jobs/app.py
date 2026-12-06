import procrastinate

from saan.config import get_settings

app = procrastinate.App(
    connector=procrastinate.PsycopgConnector(kwargs={"conninfo": get_settings().psycopg_conninfo}),
    import_paths=["saan.jobs.tasks"],
)
