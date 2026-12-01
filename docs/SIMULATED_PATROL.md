# Simulated patrol plans

Patrol zone names and weekly schedule definitions are stored in the additive `mistycare_patrol_configuration` table. Configure them through authenticated `GET` and `PUT /api/v1/safety/patrol`; schedule days use Python weekday numbering (`0` Monday through `6` Sunday), and routines are restricted to `ZONE_CHECK` and `ROUTE_WALK`.

`POST /api/v1/safety/patrol/start` validates that at least one enabled zone and schedule exist and that every scheduled route references enabled zones. It marks a simulated plan active in process memory. `POST /api/v1/safety/patrol/stop` interrupts that state. The plan does not execute when its scheduled time arrives, issue movement commands, inspect a physical area, or produce sensor observations. Status explicitly reports those capabilities as unavailable. Hardware route geometry, schedule execution, and sensor checks remain future work.
