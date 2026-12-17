"""Explorer agent: discover routes/journeys and publish them incrementally."""

from fynryx_contracts import JourneyTrace

from runtime.loop import run_agent


class ExplorerAgent:
    def __init__(self, publish_journey):
        self._publish = publish_journey

    def run(self, ctx):
        routes: list[str] = []

        def on_action(action, obs):
            if action.tool == "navigate":
                url = action.params.get("url", obs.url)
                if url not in routes:
                    routes.append(url)
                    steps = list(getattr(ctx, "trace_steps", []))
                    self._publish(
                        JourneyTrace(steps=steps, routes=list(routes))
                    )

        return run_agent(ctx, on_action=on_action)
