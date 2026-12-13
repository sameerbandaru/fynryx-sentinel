FROM node:22.12.0-slim

WORKDIR /app
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web ./apps/web
COPY packages ./packages

RUN corepack enable && pnpm install --frozen-lockfile && pnpm -C apps/web build

CMD ["pnpm", "-C", "apps/web", "start", "-p", "3000"]
