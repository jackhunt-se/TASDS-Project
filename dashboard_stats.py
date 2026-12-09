"""Read-only dashboard counts from the existing permission-checked services."""
from dataclasses import dataclass
from datetime import date

from auth import ROLES
from inventory import InventoryService, ItemKind
from jobs import JobService
from scheduling import SchedulingService


@dataclass(frozen=True)
class DashboardStats:
    open_jobs: int
    shifts_this_week: int
    stock_items: int


def load_stats(connection, auth, day=None):
    auth.require_roles(*ROLES)
    jobs = JobService(connection, auth).list_jobs()
    shifts = SchedulingService(connection, auth).list_week(day or date.today())
    inventory = InventoryService(connection, auth)
    return DashboardStats(
        sum(job.status != "Completed" for job in jobs),
        len(shifts),
        sum(len(inventory.list_items(kind)) for kind in ItemKind),
    )
