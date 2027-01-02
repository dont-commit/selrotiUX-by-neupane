"""Transport-independent access policy and operations for a connected browser."""
from . import trust
from .workspace import Problem

WORK = {"/list", "/read", "/propose", "/cancel"}


def allows(pair, operation):
    if pair.state != "viewer" or pair.expired():
        return False
    if operation == "dashboard":
        return True
    if pair.mode == "background":
        return False
    if operation == "desktop":
        return bool(pair.key) and pair.mode == "trusted" and pair.level == "Full"
    if pair.desktop:
        return False
    if operation == "workspace":
        return pair.level in ("Workspace","Full")
    return operation == "terminal" and pair.level == "Full"


def overview(pair, data):
    if not allows(pair, "dashboard"):
        raise ValueError
    share = pair.workspace if allows(pair, "workspace") else None
    return dict(always=max(0,int(pair.visit.until-pair.clock())) if pair.visit else 0,
                desktop=pair.desktop.phase if pair.desktop else None, data=data, level=pair.level, background=pair.mode == "background",
                device=trust.key_id(pair.key) if pair.key else "",
                workspace=share.summary() if share else None,
                terminal=pair.remote.phase if pair.remote and allows(pair, "terminal") else None)


def perform(pair, path, body):
    if path in ("/request-app", "/app-event"):
        if not allows(pair,"desktop"):
            raise ValueError
        if path == "/request-app":
            if pair.desktop or pair.workspace or pair.remote:
                return {"error":"End the other full app, folder or terminal session on the phone first."}
            from .desktop import Desktop
            pair.desktop = Desktop(pair.clock)
            if pair.visit:
                try:
                    pair.check_grant()
                    pair.registry.record(pair.key, "Full app · Always Connected")
                    pair.desktop.start(pair.visit.directory, pair.visit.until, True)
                except Exception:
                    pair.end_desktop()
                    raise
            return dict(ticket=pair.desktop.ticket,match=pair.desktop.match,always=bool(pair.visit))
        if not pair.desktop or not isinstance(body,dict):
            raise ValueError
        result = pair.desktop.request(body)
        if result.get("closed"):
            pair.end_desktop()
        return result
    if path == "/request-terminal":
        if not allows(pair,"terminal"):
            return {"error":"Terminal requests are disabled for this browser."}
        if pair.workspace or pair.remote:
            return {"error":"Stop folder sharing or the current terminal on the phone first."}
        from .terminal import Remote
        pair.remote = Remote(pair.clock)
        return {"ticket": pair.remote.ticket, "seconds":max(0,int(pair.deadline-pair.clock())) if pair.visit else 0}
    if path in WORK:
        if not allows(pair,"workspace") or not pair.workspace:
            raise ValueError
        try:
            result = pair.workspace.request(path, body)
        except Problem as exc:
            return {"error": str(exc)}
        except (OSError, ValueError, UnicodeError):
            return {"error":"File unavailable or changed. Refresh the folder."}
        return result
    raise ValueError
