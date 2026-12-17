from sqladmin import Admin
from starlette.applications import Starlette

from daily_reports.apps.admin.views import VIEWS
from daily_reports.clients.db import engine

app = Starlette()
admin = Admin(app, engine, title="Daily reports")
for view in VIEWS:
    admin.add_view(view)
