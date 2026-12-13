FROM node:22-slim

WORKDIR /app
COPY package.json pnpm-workspace.yaml ./
COPY apps/demo-booking ./apps/demo-booking

RUN corepack enable && pnpm install --no-frozen-lockfile && pnpm -C apps/demo-booking build

CMD ["pnpm", "-C", "apps/demo-booking", "start", "-p", "3001"]
