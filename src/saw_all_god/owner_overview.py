"""Read-only owner overview, using one authoritative mission ledger."""
from .mission import MAX_BUDGET
from .tool_router import Capability, Request, ToolRouter, ToolDenied
from .bricolage import ReadStep, run_chain
from .device_diagnostics import collect

def overview(store):
    def ledger(_):
        if store.is_stopped():
            raise ToolDenied("Owner stopped missions")
        rows=dict(store.db.execute("SELECT state,count(*) FROM god_mission_steps GROUP BY state"))
        reserved=store.db.execute("SELECT COALESCE(SUM(reserve),0) FROM god_mission_steps").fetchone()[0]
        return {"remaining_microusd":max(0,MAX_BUDGET-reserved),"reserved_microusd":reserved,
                **{name:rows.get(name,0) for name in ("queued","running","succeeded","failed","blocked")}}
    def device(_):
        if store.is_stopped():
            raise ToolDenied("Owner stopped missions")
        report=collect(include_screen=False)
        return {"platform":report["platform"],"python":report["python"],"screen":"not_requested"}
    router=ToolRouter(
        [Capability("ledger","status.read","god-mission-ledger",verified=True),
         Capability("device","status.read","god-local-host",verified=True)],
        {"ledger":ledger,"device":device})
    result=run_chain((
        ReadStep("ledger",Request("status.read","god-mission-ledger"),
                 ("remaining_microusd","reserved_microusd","queued","running","succeeded","failed","blocked")),
        ReadStep("device",Request("status.read","god-local-host"),("platform","python","screen"))),router.execute)
    return {"state":result.state,"receipts":result.receipts,"failed_step":result.failed_step,
            "owner_stopped":store.is_stopped(),"model_calls":0}
