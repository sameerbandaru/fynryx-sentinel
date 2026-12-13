from browser.interface import ActionResult, PageState


class FakeBrowserEngine:
    def __init__(self, pages, seeds=None):
        self.pages = pages
        self.seeds = seeds or {}

    def open_context(self, policy):
        return FakeBrowserContext(self.pages, self.seeds)


class FakeBrowserContext:
    def __init__(self, pages, seeds):
        self.pages = pages
        self.seeds = seeds
        self.current = next(iter(pages))

    def observe(self):
        return PageState(url=self.current, dom=dict(self.pages[self.current]))

    def act(self, action):
        return ActionResult(
            ok=True,
            action=action.model_dump(),
            state_hash=repr((self.current, self.pages[self.current])),
        )

    def reset_state(self, seed):
        self.pages[self.current].update(self.seeds.get(seed, {}))

    def close(self):
        pass
