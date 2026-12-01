"""Persistence for patrol route metadata and schedules."""

import json

from database.schema import PatrolConfiguration
from database.session_manager import transactional_session


class PatrolRepository:
    CONFIGURATION_ID = 1

    @staticmethod
    def _serialize(row):
        if row is None:
            return {"zones": [], "schedule": []}
        return {
            "zones": json.loads(row.zones_json),
            "schedule": json.loads(row.schedule_json),
        }

    def get(self):
        with transactional_session() as session:
            row = session.get(PatrolConfiguration, self.CONFIGURATION_ID)
            return self._serialize(row)

    def save(self, zones, schedule):
        with transactional_session() as session:
            row = session.get(PatrolConfiguration, self.CONFIGURATION_ID)
            if row is None:
                row = PatrolConfiguration(id=self.CONFIGURATION_ID)
                session.add(row)
            row.zones_json = json.dumps(zones, separators=(",", ":"))
            row.schedule_json = json.dumps(schedule, separators=(",", ":"))
            session.flush()
            return self._serialize(row)
