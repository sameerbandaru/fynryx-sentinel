FROM node:22.12.0-slim

WORKDIR /app
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/demo-booking ./apps/demo-booking

RUN corepack enable && pnpm install --frozen-lockfile && pnpm -C apps/demo-booking build

CMD ["pnpm", "-C", "apps/demo-booking", "start", "-p", "3001"]
