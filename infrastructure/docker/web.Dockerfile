FROM node:22-slim

WORKDIR /app
COPY package.json pnpm-workspace.yaml ./
COPY apps/web ./apps/web
COPY packages ./packages

RUN corepack enable && pnpm install --no-frozen-lockfile && pnpm -C apps/web build

CMD ["pnpm", "-C", "apps/web", "start", "-p", "3000"]
